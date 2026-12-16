(function initTooltips() {
  const tooltip = document.createElement('div');
  tooltip.className = 'th-tooltip';
  document.body.appendChild(tooltip);

  function showTooltip(el) {
    const text = el.getAttribute('data-tooltip');
    if (!text) return;
    tooltip.textContent = text;
    tooltip.style.display = 'block';
    const rect = el.getBoundingClientRect();
    const tipRect = tooltip.getBoundingClientRect();
    const left = Math.max(8, Math.min(
      rect.left + rect.width / 2 - tipRect.width / 2,
      window.innerWidth - tipRect.width - 8
    ));
    tooltip.style.left = left + 'px';
    tooltip.style.top = (rect.bottom + 6) + 'px';
  }
  function hideTooltip() {
    tooltip.style.display = 'none';
  }
  document.addEventListener('mouseover', function(e) {
    const el = e.target.closest('[data-tooltip]');
    if (el) showTooltip(el);
  });
  document.addEventListener('mouseout', function(e) {
    const el = e.target.closest('[data-tooltip]');
    const related = e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest('[data-tooltip]');
    if (el && el !== related) hideTooltip();
  });
})();

function colorClass(rate) {
  if (rate >= 95) return 'good';
  if (rate >= 80) return 'warn';
  return 'bad';
}

function readableToIso(timestamp) {
  return timestamp.replace(' ', 'T').slice(0, 19) + '.000Z';
}

// Full run window: earliest stage start → latest stage end, across ALL stages that have
// real timestamps — independent of stage 'status'. (One-shot advances stages by completion,
// not the duration clock, so keying off findLast('done') could miss the final stage and drop
// the links entirely; scanning timestamps works for every mode.)
function runWindow(stages) {
  const valid = t => t && t !== '-' && t !== 'pending' && t !== 'running';
  const starts = (stages || []).map(s => s.start_time).filter(valid);
  const ends = (stages || []).map(s => s.end_time).filter(valid);
  if (!starts.length || !ends.length) return null;
  return { start: starts[0], end: ends[ends.length - 1] };
}

function setExternalDashboardLinks(data, environments) {
  const grafanaEl = document.getElementById('grafana');
  const splunkEl = document.getElementById('splunk');
  const win = runWindow(data.stages || data.results);
  const envMatch = environments.find(e => (data.host || '').includes(e.host));

  if (win && envMatch && envMatch.grafana) {
    const startTime = readableToIso(win.start), endTime = readableToIso(win.end);
    grafanaEl.textContent = "View Grafana Dashboard ↗";
    grafanaEl.href = envMatch.grafana + '?orgId=1&from=' + startTime + '&to=' + endTime + '&timezone=utc';
  } else {
    grafanaEl.textContent = 'N/A';
    grafanaEl.removeAttribute('href');
  }

  if (win && envMatch && envMatch.splunk) {
    // Splunk's form.time_range.earliest/latest take epoch SECONDS (not ISO strings), so
    // convert the run window — this makes the link land on the exact test window.
    const earliest = Math.floor(Date.parse(readableToIso(win.start)) / 1000);
    const latest = Math.floor(Date.parse(readableToIso(win.end)) / 1000);
    splunkEl.textContent = "View Splunk Dashboard ↗";
    splunkEl.href = envMatch.splunk + '?form.time_range.earliest=' + earliest + '&form.time_range.latest=' + latest;
  } else {
    splunkEl.textContent = 'N/A';
    splunkEl.removeAttribute('href');
  }
}

function isPassCode(code) {
  return code[0] === '2' || code[0] === '3';
}

// Fails column tooltip — statusCounts is a stage's per-endpoint breakdown
// ({endpoint: {code: count}}), summed across endpoints here into one combined list. Also used
// for the per-endpoint Fails cells (see endpointRows()), passed a single-endpoint breakdown.
function failsTooltip(statusCounts) {
  const totals = {};
  Object.values(statusCounts || {}).forEach(function(codes) {
    Object.entries(codes || {}).forEach(function(entry) {
      const code = entry[0], n = entry[1];
      if (!isPassCode(code)) totals[code] = (totals[code] || 0) + n;
    });
  });
  const entries = Object.entries(totals).sort();
  if (!entries.length) return 'No failures';
  return entries.map(([code, n]) => code + ': ' + n).join(' | ');
}

function renderStatusBreakdownByEndpoint(containerId, breakdownByEndpoint) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (!breakdownByEndpoint || !breakdownByEndpoint.length) { container.innerHTML = ''; return; }
  container.innerHTML = breakdownByEndpoint.map(function(entry) {
    const rows = entry.breakdown.map(function(row) {
      return '<tr>'
        + '<td style="text-align:left;">' + row.code + '</td>'
        + '<td style="text-align:left;">' + row.label + '</td>'
        + '<td class="' + (row.pass ? 'good' : 'bad') + '" style="font-weight:700;">' + (row.pass ? 'PASS' : 'FAIL') + '</td>'
        + '<td>' + row.count + '</td>'
        + '<td>' + row.pct + '%</td>'
        + '</tr>';
    }).join('');
    return '<h3 style="color:#fff;font-size:.95rem;margin:1.5rem 0 .75rem;">' + entry.endpoint + ' — Response Breakdown</h3>'
      + '<table class="status-breakdown-table"><thead><tr>'
      + '<th style="text-align:left">Code</th><th style="text-align:left">Description</th>'
      + '<th>Type</th><th>Count</th><th>% of Total</th>'
      + '</tr></thead><tbody>' + rows + '</tbody></table>';
  }).join('');
}

// Third latency column group (stats + history tables/charts) toggles between TTFT
// (ttft_avg_ms/p95/p99 — time to first streamed token) and Adjusted (adj_avg_ms/p95/p99 —
// 504 timeouts replaced with the average successful-response time, so a handful of 29s
// timeouts don't dominate the percentile). Persisted so the choice carries across pages.
function getLatencyMode() {
  return localStorage.getItem('locustLatencyMode') || 'ttft';
}
function setLatencyMode(mode) {
  localStorage.setItem('locustLatencyMode', mode);
}
function latencyModeLabel(mode) {
  return mode === 'adjusted' ? 'Adjusted' : 'TTFT';
}
function latencyField(stage, mode, metric) {
  // TTFT (or Adjusted) for streamed calls; fall back to the plain success (200) response
  // time for non-streamed endpoints (e.g. create thread) that have no first-token metric,
  // so they still show a latency in the merged TTFT column.
  return stage[(mode === 'adjusted' ? 'adj_' : 'ttft_') + metric] || stage[metric];
}

const _expandedEndpointStages = new Set();

function endpointToggleButton(stage) {
  const names = Object.keys(stage.endpoints || {});
  if (!names.length) return '';
  const expanded = _expandedEndpointStages.has(String(stage.stage));
  return '<button type="button" class="endpoint-toggle" data-stage="' + stage.stage + '" '
    + 'onclick="toggleEndpointRows(' + stage.stage + ')">' + (expanded ? '▾' : '▸') + ' Endpoints</button>';
}

function toggleEndpointRows(stageNum) {
  const key = String(stageNum);
  const expand = !_expandedEndpointStages.has(key);
  if (expand) { _expandedEndpointStages.add(key); } else { _expandedEndpointStages.delete(key); }
  document.querySelectorAll('tr.endpoint-row[data-stage="' + key + '"]').forEach(function(tr) {
    tr.style.display = expand ? '' : 'none';
  });
  const btn = document.querySelector('.endpoint-toggle[data-stage="' + key + '"]');
  if (btn) btn.textContent = (expand ? '▾' : '▸') + ' Endpoints';
}

function endpointRows(stage, latencyMode, oneShot) {
  const names = Object.keys(stage.endpoints || {});
  if (!names.length) return '';
  const mode = latencyMode || getLatencyMode();
  const expanded = _expandedEndpointStages.has(String(stage.stage));
  return names.map(function(name) {
    const e = stage.endpoints[name];
    const hasData = e.requests > 0 || e.failures > 0;
    const l3Avg = latencyField(e, mode, 'avg_ms');
    const l3P95 = latencyField(e, mode, 'p95_ms');
    const l3P99 = latencyField(e, mode, 'p99_ms');
    return '<tr class="endpoint-row" data-stage="' + stage.stage + '" style="' + (expanded ? '' : 'display:none;') + '">'
      + '<td></td>'
      + '<td class="endpoint-name">' + name + '</td>'
      + (oneShot ? '<td></td>' : '')
      + '<td></td><td></td>'
      + '<td>' + (hasData ? (e.actual_rps || 0).toFixed(1) : '-') + '</td>'
      + '<td>' + (hasData ? (e.requests + (e.in_progress || 0)) : '-') + '</td>'
      + '<td>' + (hasData ? (e.requests - e.failures) : '-') + '</td>'
      + '<td data-tooltip="' + failsTooltip({ endpoint: e.status_counts }) + '">' + (hasData ? e.failures : '-') + '</td>'
      + '<td class="' + (hasData ? colorClass(e.success_rate) : '') + '">' + (hasData ? (e.success_rate || 0).toFixed(1) + '%' : '-') + '</td>'
      + '<td style="border-left:2px solid var(--purple);" class="' + (hasData && e.in_progress ? 'warn' : '') + '">' + (hasData ? (e.in_progress || 0) : '-') + '</td>'
      + '<td style="border-left:2px solid var(--blue);">' + (hasData && l3Avg ? l3Avg.toFixed(0) : '-') + '</td>'
      + '<td>' + (hasData && l3P95 ? l3P95.toFixed(0) : '-') + '</td>'
      + '<td>' + (hasData && l3P99 ? l3P99.toFixed(0) : '-') + '</td>'
      + '<td style="border-left:2px solid var(--warning);">' + (hasData && e.complete_avg_ms ? e.complete_avg_ms.toFixed(0) : '-') + '</td>'
      + '<td>' + (hasData && e.complete_p95_ms ? e.complete_p95_ms.toFixed(0) : '-') + '</td>'
      + '<td>' + (hasData && e.complete_p99_ms ? e.complete_p99_ms.toFixed(0) : '-') + '</td>'
      + '</tr>';
  }).join('');
}
function latencyModeTooltip(mode, metric) {
  if (mode === 'adjusted') {
    if (metric === 'avg_ms') return 'Adjusted average response time: 504 timeouts replaced with the average successful (200) response time, in milliseconds — so a few timeouts don\'t dominate the number.';
    return 'Adjusted ' + metric.replace('_ms', '') + ' response time (504 timeouts replaced with average successful response time), in milliseconds';
  }
  if (metric === 'avg_ms') return 'Time to first token: elapsed from sending the stream request to the first streamed SSE event, in milliseconds. Measures perceived responsiveness, independent of total generation time.';
  return metric.replace('_ms', '') + ' time to first token, in milliseconds';
}
function applyLatencyModeHeaders(mode) {
  ['avg_ms', 'p95_ms', 'p99_ms'].forEach(function(metric) {
    const th = document.getElementById('th-latency3-' + metric.replace('_ms', ''));
    if (!th) return;
    th.textContent = metric === 'avg_ms' ? 'Avg (' + latencyModeLabel(mode) + ')' : metric.slice(0, 3).toUpperCase() + ' (' + latencyModeLabel(mode) + ')';
    th.setAttribute('data-tooltip', latencyModeTooltip(mode, metric));
  });
}
function initLatencyModeSelect(selectEl, onChange) {
  selectEl.value = getLatencyMode();
  applyLatencyModeHeaders(selectEl.value);
  selectEl.addEventListener('change', function() {
    setLatencyMode(selectEl.value);
    applyLatencyModeHeaders(selectEl.value);
    onChange(selectEl.value);
  });
}

function renderCharts(stages, latencyMode) {
  const mode = latencyMode || getLatencyMode();
  const hold = stages.filter(s => s.chartable);
  if (!hold.length) { document.getElementById('charts').innerHTML = ''; return; }

  const svgW = 700, svgH = 220, PAD = {t:20, r:20, b:40, l:55};
  const plotW = svgW - PAD.l - PAD.r;
  const plotH = svgH - PAD.t - PAD.b;

  function xPos(i, total) {
    return total <= 1 ? PAD.l + plotW / 2 : PAD.l + (i / (total - 1)) * plotW;
  }

  function makeLine(series, maxY, decimals, suffix, labels) {
    const points = series.data;
    if (!points.length) return '';
    const dash = series.dashed ? ' stroke-dasharray="6,4"' : '';
    const path = points.map((p, i) => {
      const x = xPos(i, points.length);
      const y = PAD.t + plotH - (p / maxY) * plotH;
      return (i === 0 ? 'M' : 'L') + x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    // Exact-value tooltip per point (uses the same shared [data-tooltip] mechanism as the
    // table tooltips) — lets the user read the precise number instead of eyeballing the chart.
    const dots = points.map((p, i) => {
      const x = xPos(i, points.length);
      const y = PAD.t + plotH - (p / maxY) * plotH;
      const label = labels && labels[i] != null ? labels[i] + ': ' : '';
      const tip = `${series.name} — ${label}${p.toFixed(decimals)}${suffix}`;
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="4.5" fill="${series.color}" data-tooltip="${tip}"/>`;
    }).join('');
    return `<path d="${path}" fill="none" stroke="${series.color}" stroke-width="2"${dash}/>${dots}`;
  }

  function makeLineChart(title, series, labels, opts) {
    opts = opts || {};
    const allVals = series.flatMap(s => s.data);
    const rawMax = Math.max(...allVals, 0);
    const maxY = opts.maxY != null ? opts.maxY : (rawMax > 0 ? rawMax * 1.1 : 1);
    const suffix = opts.suffix || '';
    const decimals = maxY < 10 ? 2 : maxY < 100 ? 1 : 0;

    let grid = '';
    for (let i = 0; i <= 4; i++) {
      const y = PAD.t + (i / 4) * plotH;
      const val = ((4 - i) / 4 * maxY).toFixed(decimals);
      grid += `<line x1="${PAD.l}" y1="${y}" x2="${svgW-PAD.r}" y2="${y}" stroke="var(--bg-hover)" stroke-width="1"/>`;
      grid += `<text x="${PAD.l-8}" y="${y+4}" text-anchor="end" fill="var(--text-faint)" font-size="10">${val}${suffix}</text>`;
    }

    let xLabels = '';
    labels.forEach((lbl, i) => {
      const x = xPos(i, labels.length);
      xLabels += `<text x="${x}" y="${svgH - PAD.b + 18}" text-anchor="middle" fill="var(--text-muted)" font-size="10">${lbl}</text>`;
      xLabels += `<line x1="${x}" y1="${PAD.t}" x2="${x}" y2="${PAD.t+plotH}" stroke="var(--bg-hover)" stroke-width="0.5" stroke-dasharray="3"/>`;
    });

    const lines = series.map(s => makeLine(s, maxY, decimals, suffix, labels)).join('');
    const legend = series.map(s =>
      `<span style="margin-right:1rem;"><span style="display:inline-block;width:12px;height:3px;background:${s.color};margin-right:4px;vertical-align:middle;"></span><span style="color:var(--text-dim);font-size:.75rem;">${s.name}</span></span>`
    ).join('');

    return `<div style="background:var(--bg-card);border-radius:8px;padding:1rem;border:1px solid var(--border);">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:.5rem;">
        <h3 style="color:#fff;font-size:.9rem;">${title}</h3>
        <div>${legend}</div>
      </div>
      <svg width="100%" viewBox="0 0 ${svgW} ${svgH}">${grid}${xLabels}${lines}</svg>
    </div>`;
  }

  const labels = hold.map(s => s.target_users != null ? s.target_users + ' users' : s.rps_target + ' rps');
  const hasRpsTarget = hold.some(s => s.rps_target != null);
  const rpsSeries = hasRpsTarget ? [
    {name: 'Target', data: hold.map(s => s.rps_target || 0), color: 'var(--warning)', dashed: true},
    {name: 'Actual', data: hold.map(s => s.actual_rps), color: 'var(--accent)'},
  ] : [
    {name: 'Actual', data: hold.map(s => s.actual_rps), color: 'var(--accent)'},
  ];
  const charts = document.getElementById('charts');
  charts.innerHTML =
    makeLineChart(hasRpsTarget ? 'RPS — Target vs Actual' : 'Actual RPS', rpsSeries, labels) +
    makeLineChart('Success Rate', [
      {name: 'Success %', data: hold.map(s => s.success_rate), color: 'var(--accent)'},
    ], labels, {maxY: 100, suffix: '%'}) +
    makeLineChart('Avg Response Time (ms)', [
      {name: '200 only', data: hold.map(s => s.avg_ms || 0), color: 'var(--accent)'},
      {name: 'All status', data: hold.map(s => s.all_avg_ms || 0), color: 'var(--warning)'},
      {name: latencyModeLabel(mode), data: hold.map(s => latencyField(s, mode, 'avg_ms') || 0), color: 'var(--blue)'},
    ], labels) +
    makeLineChart('P95 Response Time (ms)', [
      {name: '200 only', data: hold.map(s => s.p95_ms || 0), color: 'var(--accent)'},
      {name: 'All status', data: hold.map(s => s.all_p95_ms || 0), color: 'var(--warning)'},
      {name: latencyModeLabel(mode), data: hold.map(s => latencyField(s, mode, 'p95_ms') || 0), color: 'var(--blue)'},
    ], labels);
}