// The portal's copy of a Locust run page (tdi-sdet-ia tdi_ai_testing/locust/web_ui/
// history_detail_page.html + charts.js), drawn from the run's saved results.json.
//
// Differences from the original, on purpose:
//  * the run record is embedded in the page (no /api/history fetch, no runner needed);
//  * every value from the record is escaped before it reaches innerHTML, because the
//    page is served from the portal's origin; the original inserted it as-is;
//  * no inline event handlers (the page's CSP has no 'unsafe-inline' for scripts).
(function () {
  "use strict";

  const esc = (value) => String(value == null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  const num = (value) => (typeof value === "number" && isFinite(value) ? value : 0);
  const $ = (id) => document.getElementById(id);

  // ---- shared tooltip, as in charts.js ----
  const tooltip = document.createElement("div");
  tooltip.className = "th-tooltip";
  document.body.appendChild(tooltip);
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest && e.target.closest("[data-tooltip]");
    if (!el) return;
    tooltip.textContent = el.getAttribute("data-tooltip");  // textContent: never parsed as HTML
    tooltip.style.display = "block";
    const rect = el.getBoundingClientRect(), tip = tooltip.getBoundingClientRect();
    tooltip.style.left = Math.max(8, Math.min(rect.left + rect.width / 2 - tip.width / 2,
                                              window.innerWidth - tip.width - 8)) + "px";
    tooltip.style.top = (rect.bottom + 6) + "px";
  });
  document.addEventListener("mouseout", (e) => {
    const el = e.target.closest && e.target.closest("[data-tooltip]");
    const related = e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest("[data-tooltip]");
    if (el && el !== related) tooltip.style.display = "none";
  });

  const colorClass = (rate) => (rate >= 95 ? "good" : rate >= 80 ? "warn" : "bad");
  const isPassCode = (code) => code[0] === "2" || code[0] === "3";

  function failsTooltip(statusCounts) {
    const totals = {};
    Object.values(statusCounts || {}).forEach((codes) => {
      Object.entries(codes || {}).forEach(([code, n]) => {
        if (!isPassCode(String(code))) totals[code] = (totals[code] || 0) + num(n);
      });
    });
    const entries = Object.entries(totals).sort();
    return entries.length ? entries.map(([code, n]) => code + ": " + n).join(" | ") : "No failures";
  }

  // ---- TTFT / Adjusted switch, remembered across visits like the original ----
  const MODE_KEY = "locustLatencyMode";
  const getMode = () => { try { return localStorage.getItem(MODE_KEY) || "ttft"; } catch (e) { return "ttft"; } };
  const setMode = (m) => { try { localStorage.setItem(MODE_KEY, m); } catch (e) { /* private mode */ } };
  const modeLabel = (m) => (m === "adjusted" ? "Adjusted" : "TTFT");
  const latencyField = (s, m, metric) => num(s[(m === "adjusted" ? "adj_" : "ttft_") + metric]) || num(s[metric]);
  function modeTooltip(m, metric) {
    if (m === "adjusted") {
      return metric === "avg_ms"
        ? "Adjusted average response time: 504 timeouts replaced with the average successful (200) response time, in milliseconds."
        : "Adjusted " + metric.replace("_ms", "") + " response time (504 timeouts replaced with average successful response time), in milliseconds";
    }
    return metric === "avg_ms"
      ? "Time to first token: elapsed from sending the stream request to the first streamed SSE event, in milliseconds."
      : metric.replace("_ms", "") + " time to first token, in milliseconds";
  }
  function applyModeHeaders(m) {
    ["avg_ms", "p95_ms", "p99_ms"].forEach((metric) => {
      const th = $("th-latency3-" + metric.replace("_ms", ""));
      if (!th) return;
      th.textContent = (metric === "avg_ms" ? "Avg" : metric.slice(0, 3).toUpperCase()) + " (" + modeLabel(m) + ")";
      th.setAttribute("data-tooltip", modeTooltip(m, metric));
    });
  }

  // ---- endpoint rows: collapsed by default, toggled by delegation (no inline onclick) ----
  const expanded = new Set();
  const cell = (hasData, value) => (hasData ? value : "-");
  const ms = (hasData, value) => (hasData && value ? value.toFixed(0) : "-");

  function metricCells(s, m, hasData) {
    hasData = hasData || num(s.in_progress) > 0;
    return "<td>" + cell(hasData, num(s.actual_rps).toFixed(1)) + "</td>"
      + "<td>" + cell(hasData, num(s.requests) + num(s.in_progress)) + "</td>"
      + "<td>" + cell(hasData, num(s.requests) - num(s.failures)) + "</td>"
      + '<td data-tooltip="' + esc(failsTooltip(s.status_counts)) + '">' + cell(hasData, num(s.failures)) + "</td>"
      + '<td class="' + (hasData ? colorClass(num(s.success_rate)) : "") + '">'
      + cell(hasData, num(s.success_rate).toFixed(1) + "%") + "</td>"
      + '<td style="border-left:2px solid var(--purple);" class="' + (hasData && num(s.in_progress) ? "warn" : "") + '">'
      + cell(hasData, num(s.in_progress)) + "</td>"
      + '<td style="border-left:2px solid var(--blue);">' + ms(hasData, latencyField(s, m, "avg_ms")) + "</td>"
      + "<td>" + ms(hasData, latencyField(s, m, "p95_ms")) + "</td>"
      + "<td>" + ms(hasData, latencyField(s, m, "p99_ms")) + "</td>"
      + '<td style="border-left:2px solid var(--warning);">' + ms(hasData, num(s.complete_avg_ms)) + "</td>"
      + "<td>" + ms(hasData, num(s.complete_p95_ms)) + "</td>"
      + "<td>" + ms(hasData, num(s.complete_p99_ms)) + "</td>";
  }

  function stageRows(s, m, oneShot) {
    const hasData = num(s.requests) > 0 || num(s.failures) > 0 || num(s.in_progress) > 0;
    const tag = s.type === "ramp"
      ? '<span style="color:var(--warning);font-size:.7rem;margin-left:.3rem;">RAMP</span>'
      : '<span style="color:var(--accent);font-size:.7rem;margin-left:.3rem;">HOLD</span>';
    const key = String(s.stage);
    const names = Object.keys(s.endpoints || {});
    const open = expanded.has(key);
    const toggle = names.length
      ? '<button type="button" class="endpoint-toggle" data-stage="' + esc(key) + '">'
        + (open ? "▾" : "▸") + " Endpoints</button>"
      : "";
    const duration = oneShot
      ? '<td style="text-align:left;font-size:.75rem;">' + (s.status === "pending" ? "-" : esc(num(s.elapsed_sec)) + "s") + "</td>"
      : "";
    let html = "<tr>"
      + '<td style="text-align:left;color:var(--text-muted);">' + esc(s.stage) + "</td>"
      + '<td style="text-align:left;font-weight:600;white-space:nowrap;">' + esc(s.label) + " " + tag + toggle + "</td>"
      + duration
      + '<td style="font-size:.75rem;">' + esc(s.start_time) + "</td>"
      + '<td style="font-size:.75rem;">' + esc(s.end_time) + "</td>"
      + metricCells(s, m, hasData) + "</tr>";
    names.forEach((name) => {
      const e = s.endpoints[name] || {};
      const epData = num(e.requests) > 0 || num(e.failures) > 0 || num(e.in_progress) > 0;
      html += '<tr class="endpoint-row" data-stage="' + esc(key) + '" style="' + (open ? "" : "display:none;") + '">'
        + '<td></td><td class="endpoint-name">' + esc(name) + "</td>"
        + (oneShot ? "<td></td>" : "") + "<td></td><td></td>"
        + metricCells({ ...e, status_counts: { endpoint: e.status_counts } }, m, epData) + "</tr>";
    });
    return html;
  }

  document.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest(".endpoint-toggle");
    if (!btn) return;
    const key = btn.getAttribute("data-stage");
    const open = !expanded.has(key);
    if (open) expanded.add(key); else expanded.delete(key);
    document.querySelectorAll("tr.endpoint-row").forEach((tr) => {
      if (tr.getAttribute("data-stage") === key) tr.style.display = open ? "" : "none";
    });
    btn.textContent = (open ? "▾" : "▸") + " Endpoints";
  });

  function renderBreakdown(entries) {
    const box = $("status-breakdown");
    if (!Array.isArray(entries) || !entries.length) { box.innerHTML = ""; return; }
    box.innerHTML = entries.map((entry) => {
      const rows = (entry.breakdown || []).map((row) => "<tr>"
        + '<td style="text-align:left;">' + esc(row.code) + "</td>"
        + '<td style="text-align:left;">' + esc(row.label) + "</td>"
        + '<td class="' + (row.pass ? "good" : "bad") + '" style="font-weight:700;">' + (row.pass ? "PASS" : "FAIL") + "</td>"
        + "<td>" + esc(num(row.count)) + "</td><td>" + esc(num(row.pct)) + "%</td></tr>").join("");
      return '<h3 style="color:#fff;font-size:.95rem;margin:1.5rem 0 .75rem;">' + esc(entry.endpoint) + " — Response Breakdown</h3>"
        + '<table class="status-breakdown-table"><thead><tr><th style="text-align:left">Code</th>'
        + '<th style="text-align:left">Description</th><th>Type</th><th>Count</th><th>% of Total</th>'
        + "</tr></thead><tbody>" + rows + "</tbody></table>";
    }).join("");
  }

  // ---- charts: the same four SVG line charts as charts.js ----
  function renderCharts(stages, m) {
    const hold = stages.filter((s) => s.chartable);
    const box = $("charts");
    if (!hold.length) { box.innerHTML = ""; return; }
    const W = 700, H = 220, P = { t: 20, r: 20, b: 40, l: 55 };
    const pw = W - P.l - P.r, ph = H - P.t - P.b;
    const xPos = (i, n) => (n <= 1 ? P.l + pw / 2 : P.l + (i / (n - 1)) * pw);

    function chart(title, series, labels, opts) {
      opts = opts || {};
      const all = series.flatMap((s) => s.data);
      const rawMax = Math.max(...all, 0);
      const maxY = opts.maxY != null ? opts.maxY : (rawMax > 0 ? rawMax * 1.1 : 1);
      const suffix = opts.suffix || "";
      const dec = maxY < 10 ? 2 : maxY < 100 ? 1 : 0;
      let svg = "";
      for (let i = 0; i <= 4; i++) {
        const y = P.t + (i / 4) * ph;
        svg += '<line x1="' + P.l + '" y1="' + y + '" x2="' + (W - P.r) + '" y2="' + y + '" stroke="var(--bg-hover)" stroke-width="1"/>'
          + '<text x="' + (P.l - 8) + '" y="' + (y + 4) + '" text-anchor="end" fill="var(--text-faint)" font-size="10">'
          + ((4 - i) / 4 * maxY).toFixed(dec) + esc(suffix) + "</text>";
      }
      labels.forEach((label, i) => {
        const x = xPos(i, labels.length);
        svg += '<text x="' + x + '" y="' + (H - P.b + 18) + '" text-anchor="middle" fill="var(--text-muted)" font-size="10">' + esc(label) + "</text>"
          + '<line x1="' + x + '" y1="' + P.t + '" x2="' + x + '" y2="' + (P.t + ph) + '" stroke="var(--bg-hover)" stroke-width="0.5" stroke-dasharray="3"/>';
      });
      series.forEach((s) => {
        if (!s.data.length) return;
        const pts = s.data.map((v, i) => [xPos(i, s.data.length), P.t + ph - (v / maxY) * ph]);
        svg += '<path d="' + pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ")
          + '" fill="none" stroke="' + s.color + '" stroke-width="2"' + (s.dashed ? ' stroke-dasharray="6,4"' : "") + "/>";
        svg += pts.map((p, i) => '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="4.5" fill="' + s.color
          + '" data-tooltip="' + esc(s.name + " — " + labels[i] + ": " + s.data[i].toFixed(dec) + suffix) + '"/>').join("");
      });
      const legend = series.map((s) => '<span style="margin-right:1rem;"><span style="display:inline-block;width:12px;height:3px;background:'
        + s.color + ';margin-right:4px;vertical-align:middle;"></span><span style="color:var(--text-dim);font-size:.75rem;">'
        + esc(s.name) + "</span></span>").join("");
      return '<div style="background:var(--bg-card);border-radius:8px;padding:1rem;border:1px solid var(--border);">'
        + '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.5rem;">'
        + '<h3 style="color:#fff;font-size:.9rem;">' + esc(title) + "</h3><div>" + legend + "</div></div>"
        + '<svg width="100%" viewBox="0 0 ' + W + " " + H + '">' + svg + "</svg></div>";
    }

    const labels = hold.map((s) => (s.target_users != null ? s.target_users + " users" : num(s.rps_target) + " rps"));
    const target = hold.some((s) => s.rps_target != null);
    const rps = target
      ? [{ name: "Target", data: hold.map((s) => num(s.rps_target)), color: "var(--warning)", dashed: true },
         { name: "Actual", data: hold.map((s) => num(s.actual_rps)), color: "var(--accent)" }]
      : [{ name: "Actual", data: hold.map((s) => num(s.actual_rps)), color: "var(--accent)" }];
    box.innerHTML = chart(target ? "RPS — Target vs Actual" : "Actual RPS", rps, labels)
      + chart("Success Rate", [{ name: "Success %", data: hold.map((s) => num(s.success_rate)), color: "var(--accent)" }],
              labels, { maxY: 100, suffix: "%" })
      + chart("Avg Response Time (ms)", [
          { name: "200 only", data: hold.map((s) => num(s.avg_ms)), color: "var(--accent)" },
          { name: "All status", data: hold.map((s) => num(s.all_avg_ms)), color: "var(--warning)" },
          { name: modeLabel(m), data: hold.map((s) => latencyField(s, m, "avg_ms")), color: "var(--blue)" }], labels)
      + chart("P95 Response Time (ms)", [
          { name: "200 only", data: hold.map((s) => num(s.p95_ms)), color: "var(--accent)" },
          { name: "All status", data: hold.map((s) => num(s.all_p95_ms)), color: "var(--warning)" },
          { name: modeLabel(m), data: hold.map((s) => latencyField(s, m, "p95_ms")), color: "var(--blue)" }], labels);
  }

  // ---- the page ----
  const data = JSON.parse($("run-data").textContent);
  const results = Array.isArray(data.results) ? data.results : [];

  function render() {
    const m = getMode();
    applyModeHeaders(m);
    $("tbody").innerHTML = results.length
      ? results.map((s) => stageRows(s, m, !!data.one_shot)).join("")
      : '<tr><td colspan="17" class="empty-state">No stage results were saved for this run.</td></tr>';
    renderCharts(results, m);
  }

  const mode = $("mode");
  mode.textContent = data.mode ? String(data.mode).toUpperCase() : "-";
  mode.className = "mode-tag" + (data.mode === "stress" ? " mode-stress" : data.mode === "rps" ? " mode-rps" : "");
  const oneShot = $("one-shot");
  oneShot.textContent = data.one_shot ? "ON" : "OFF";
  oneShot.className = "one-shot-tag " + (data.one_shot ? "on" : "off");
  $("ts").textContent = data.timestamp || "-";
  $("host").textContent = data.host || "-";
  $("auth-method").textContent = data.auth_method ? String(data.auth_method).toUpperCase() : "-";
  $("sent").textContent = num(data.total_sent) || num(data.total_ok) + num(data.total_failures) || "-";
  $("ok").textContent = data.total_ok != null ? num(data.total_ok) : "-";
  $("fails").textContent = data.total_failures != null ? num(data.total_failures) : "-";
  $("target").textContent = Object.entries(data.endpoints || {}).map(([k, v]) => k + ": " + v).join(" | ") || "-";
  $("th-duration").style.display = data.one_shot ? "" : "none";
  $("th-inprogress").textContent = "Incomplete";
  $("th-inprogress").setAttribute("data-tooltip",
    "Tasks that STARTED but never finished within the run — still in flight when the test stopped.");

  const select = $("latency-mode-select");
  select.value = getMode();
  select.addEventListener("change", () => { setMode(select.value); render(); });
  renderBreakdown(data.status_breakdown_by_endpoint);
  render();
})();
