(function oktaAiCostBootstrap() {
  "use strict";

  /**
   * AI Cost Awareness for Open WebUI — Okta Brand
   *
   * Environmental impact methodology and Antarctica OTM API usage are derived
   * from the AI Wattch open-source browser extension by Antarctica.
   *   https://github.com/antarctica-io/ai-wattch
   *
   * AI Wattch measures the energy, carbon, and water footprint of LLM queries
   * using the One Token Model (OTM) methodology. This integration adapts that
   * approach to surface efficiency nudges directly within Open WebUI.
   */

  // ─── Debug Logger ─────────────────────────────────────────────────────────
  // Prefix all output so it's easy to filter in console: "[AICost]"

  function dbg() {
    var args = Array.prototype.slice.call(arguments);
    args.unshift("[AICost]");
    console.log.apply(console, args);
  }

  // ─── Constants ────────────────────────────────────────────────────────────

  var ANTARCTICA_API = "https://otm-api.antarctica.io/v1/ai-wattch/calculate";
  var NUDGE_COOLDOWN_KEY = "owui_cost_nudge_ts";
  var NUDGE_SUPPRESS_KEY = "owui_cost_nudge_suppress";
  var NUDGE_COOLDOWN_MS = 5 * 60 * 1000; // 5 minutes
  var NUDGE_AUTODISMISS_MS = 10000;
  var MODELS_CACHE_KEY = "owui_cost_models_cache";

  // Global average carbon intensity + WUE (same defaults as AI-Wattch)
  var DEFAULT_EMISSION_FACTOR = 0.233;
  var DEFAULT_WUE_OFFSITE = 3.255280583;

  // ─── Model Tier Definitions ───────────────────────────────────────────────
  // tier 1 = efficient, tier 2 = balanced, tier 3 = powerful
  // antarcticaId: the modelId format expected by the Antarctica OTM API
  // (matches AI-Wattch's modelDefinitions.ts where available)

  // antarcticaId: closest model ID the Antarctica API actually accepts (tested).
  // Claude 4+ IDs all 404 — map to nearest Claude 3-era equivalent with real data.
  // GPT IDs match exactly. Null = omit modelId from request (API returns zeros).
  var MODEL_TIERS = [
    // Tier 1 – Efficient
    { pattern: /haiku/i,            tier: 1, antarcticaId: "claude-3.5-haiku" },
    { pattern: /gpt-4o-mini/i,      tier: 1, antarcticaId: "gpt-4o-mini" },
    { pattern: /gpt-4\.1-mini/i,    tier: 1, antarcticaId: "gpt-4o-mini" },
    { pattern: /gpt-4\.5-mini/i,    tier: 1, antarcticaId: "gpt-4o-mini" },
    { pattern: /flash/i,            tier: 1, antarcticaId: null },
    { pattern: /nano/i,             tier: 1, antarcticaId: null },
    { pattern: /mini/i,             tier: 1, antarcticaId: "gpt-4o-mini" },
    // Tier 2 – Balanced
    { pattern: /sonnet/i,           tier: 2, antarcticaId: "claude-3.7-sonnet" },
    { pattern: /gpt-4\.1\b/i,       tier: 2, antarcticaId: "gpt-4.1" },
    { pattern: /gpt-4o\b/i,         tier: 2, antarcticaId: "gpt-4o" },
    { pattern: /mistral/i,          tier: 2, antarcticaId: null },
    { pattern: /llama/i,            tier: 2, antarcticaId: null },
    { pattern: /gemini.*pro/i,      tier: 2, antarcticaId: null },
    // Tier 3 – Powerful
    // All Claude 4+ opus IDs 404 → fall back to claude-opus-3 for best approximation
    { pattern: /opus/i,             tier: 3, antarcticaId: "claude-opus-3" },
    { pattern: /gpt-5\b/i,          tier: 3, antarcticaId: null },
    { pattern: /gpt-4\.5\b/i,       tier: 3, antarcticaId: null },
    { pattern: /\bo1\b/i,           tier: 3, antarcticaId: null },
    { pattern: /\bo3\b/i,           tier: 3, antarcticaId: null },
    { pattern: /\bo4\b/i,           tier: 3, antarcticaId: null }
  ];

  var TIER_LABELS = {
    1: { text: "● Efficient", cssClass: "owui-cost-tier-1",
         tooltip: "Efficient: lower energy use. Best for quick answers and simple tasks." },
    2: { text: "● Balanced",  cssClass: "owui-cost-tier-2",
         tooltip: "Balanced: moderate energy use. Good for writing, analysis, and most coding." },
    3: { text: "● Powerful",  cssClass: "owui-cost-tier-3",
         tooltip: "Powerful: higher energy use. Best for complex reasoning and hard problems." }
  };

  // Complexity keywords that indicate a query needs more reasoning power
  var COMPLEX_KEYWORDS = [
    /analyz/i, /analyse/i, /research/i, /compar/i, /contrast/i,
    /explain.*detail/i, /comprehensive/i, /thorough/i,
    /write a (function|class|script|program|module|api|test)/i,
    /```/, /\bcode\b/i, /\bdebug\b/i, /\brefactor\b/i,
    /equation/i, /formula/i, /calcul/i, /derivative/i, /integral/i,
    /statistic/i, /translate/i, /summarize/i, /summary/i
  ];

  // ─── State ────────────────────────────────────────────────────────────────

  var state = {
    availableModels: [], // fetched from /api/models
    nudgeEl: null        // active nudge element (if any)
  };

  // Conversation-tracking state (separate to keep concerns clear)
  var conv = {
    pendingPrompt: "",
    pendingModel: "",
    awaitingResponse: false,
    stabilizeTimer: null
  };

  // ─── Utility ──────────────────────────────────────────────────────────────

  function getModelTier(modelName) {
    if (!modelName) { return null; }
    var i;
    for (i = 0; i < MODEL_TIERS.length; i++) {
      if (MODEL_TIERS[i].pattern.test(modelName)) {
        return MODEL_TIERS[i];
      }
    }
    return null;
  }

  function estimateTokens(text) {
    if (!text) { return 10; }
    return Math.max(10, Math.ceil(text.length / 4));
  }

  function isSimpleQuery(text) {
    if (!text) { return false; }
    if (text.length > 200) { return false; }
    var i;
    for (i = 0; i < COMPLEX_KEYWORDS.length; i++) {
      if (COMPLEX_KEYWORDS[i].test(text)) { return false; }
    }
    return true;
  }

  function nudgeSuppressed() {
    try {
      return !!localStorage.getItem(NUDGE_SUPPRESS_KEY);
    } catch (e) { return false; }
  }

  function nudgeOnCooldown() {
    try {
      var ts = parseInt(sessionStorage.getItem(NUDGE_COOLDOWN_KEY) || "0", 10);
      return (Date.now() - ts) < NUDGE_COOLDOWN_MS;
    } catch (e) { return false; }
  }

  function recordNudgeShown() {
    try { sessionStorage.setItem(NUDGE_COOLDOWN_KEY, String(Date.now())); } catch (e) {}
  }

  function suppressNudgePermanently() {
    try { localStorage.setItem(NUDGE_SUPPRESS_KEY, "1"); } catch (e) {}
  }

  // ─── Badge Tooltip ────────────────────────────────────────────────────────
  // Native `title` tooltips are suppressed by Chrome in many contexts.
  // We create a single shared <div> anchored to document.body instead.

  var tooltipEl = null;

  function showBadgeTooltip(badge) {
    var text = badge.getAttribute("data-tooltip");
    if (!text) { return; }

    if (!tooltipEl) {
      tooltipEl = document.createElement("div");
      tooltipEl.className = "owui-badge-tooltip";
      document.body.appendChild(tooltipEl);
    }

    tooltipEl.textContent = text;
    tooltipEl.style.display = "block";

    // Position above the badge, centred horizontally
    var rect = badge.getBoundingClientRect();
    var scrollX = window.scrollX || window.pageXOffset || 0;
    var scrollY = window.scrollY || window.pageYOffset || 0;

    // Temporarily show to measure width
    tooltipEl.style.left = "0px";
    tooltipEl.style.top  = "0px";
    var tipW = tooltipEl.offsetWidth;
    var tipH = tooltipEl.offsetHeight;

    var left = rect.left + scrollX + rect.width / 2 - tipW / 2;
    var top  = rect.top  + scrollY - tipH - 8;

    // Keep within viewport horizontally
    left = Math.max(8, Math.min(left, window.innerWidth + scrollX - tipW - 8));
    // Flip below if too close to top
    if (top < scrollY + 4) { top = rect.bottom + scrollY + 8; }

    tooltipEl.style.left = left + "px";
    tooltipEl.style.top  = top  + "px";
  }

  function hideBadgeTooltip() {
    if (tooltipEl) { tooltipEl.style.display = "none"; }
  }

  function attachBadgeTooltip(badge, tooltipText) {
    badge.setAttribute("data-tooltip", tooltipText);
    badge.addEventListener("mouseenter", function() { showBadgeTooltip(badge); });
    badge.addEventListener("mouseleave", hideBadgeTooltip);
  }

  function findTier1Alternative() {
    var i;
    for (i = 0; i < state.availableModels.length; i++) {
      var t = getModelTier(state.availableModels[i]);
      if (t && t.tier === 1) { return state.availableModels[i]; }
    }
    return null;
  }

  function focusModelSelector() {
    var el = document.querySelector("[id^='model-selector-'][id$='-button']");
    if (el) { el.click(); el.focus(); }
  }

  // Programmatically switch the model by:
  //   1. Opening the dropdown
  //   2. Typing the model ID into the search input (Svelte bind:value needs an input event)
  //   3. Clicking the first filtered option
  function switchToAlternativeModel(modelId) {
    if (!modelId) { focusModelSelector(); return; }

    var trigger = document.querySelector("[id^='model-selector-'][id$='-button']");
    if (!trigger) { return; }

    // Open the dropdown
    trigger.click();

    // Wait for the dropdown DOM (search input + options) to render
    setTimeout(function() {
      var searchInput = document.getElementById("model-search-input");

      if (searchInput) {
        // Svelte bind:value requires a native input event to pick up the change
        searchInput.value = modelId;
        searchInput.dispatchEvent(new Event("input", { bubbles: true }));

        // Wait for Svelte to re-render filtered list, then click first option
        setTimeout(function() {
          var options = document.querySelectorAll(
            "[role='listbox'] button[type='button'], [role='option']"
          );
          if (options.length > 0) {
            dbg("switchToAlternativeModel: clicking first option for", modelId);
            options[0].click();
          } else {
            dbg("switchToAlternativeModel: no options found after search");
          }
        }, 250);

      } else {
        // No search input — fall back to clicking any option whose text matches
        dbg("switchToAlternativeModel: no search input, falling back to text match");
        var allOptions = document.querySelectorAll(
          "[role='listbox'] button[type='button'], [role='option']"
        );
        var modelLower = modelId.toLowerCase();
        var i;
        for (i = 0; i < allOptions.length; i++) {
          var text = extractCleanText(allOptions[i]).trim().toLowerCase();
          if (text.indexOf(modelLower) !== -1 || modelLower.indexOf(text) !== -1) {
            allOptions[i].click();
            return;
          }
        }
      }
    }, 350);
  }

  // ─── Model List Fetch ─────────────────────────────────────────────────────

  function fetchAvailableModels() {
    // /api/models is the Open WebUI models endpoint (same origin, no CORS)
    fetch("/api/models")
      .then(function(r) { return r.ok ? r.json() : null; })
      .then(function(data) {
        if (!data) { return; }
        var models = [];
        // OW returns { data: [...] } (OpenAI-compatible)
        var list = data.data || data.models || (Array.isArray(data) ? data : []);
        list.forEach(function(m) {
          var id = (m.id || m.name || "").toString();
          if (id) { models.push(id); }
        });
        state.availableModels = models;
        // Cache briefly so we don't re-fetch on every page navigation
        try { sessionStorage.setItem(MODELS_CACHE_KEY, JSON.stringify(models)); } catch (e) {}
      })
      .catch(function() { /* silent */ });
  }

  function loadCachedModels() {
    try {
      var raw = sessionStorage.getItem(MODELS_CACHE_KEY);
      if (raw) { state.availableModels = JSON.parse(raw); }
    } catch (e) {}
  }

  // ─── Current Model Detection ──────────────────────────────────────────────

  // Recursively extract text from a node, skipping our badge spans and SVG icons.
  // Needed because the OW trigger button nests the model name inside a flex <div>,
  // so a shallow childNodes walk on the button includes badge text via textContent.
  function extractCleanText(node) {
    var out = "";
    node.childNodes.forEach(function(n) {
      if (n.nodeType === 3) {
        out += n.textContent;
      } else if (n.nodeType === 1) {
        var tag = n.tagName ? n.tagName.toLowerCase() : "";
        var hasBadgeClass = n.classList && n.classList.contains("owui-cost-badge");
        if (!hasBadgeClass && tag !== "svg") {
          out += extractCleanText(n);
        }
      }
    });
    return out;
  }

  function readCurrentModelFromDOM() {
    // Confirmed selector from OW v0.8.12 source: model-selector-{id}-button
    var selectors = [
      "[id^='model-selector-'][id$='-button']",
      "button[aria-haspopup='listbox']",
      "[class*='ModelSelector'] span",
      "[class*='model-selector'] span",
      "#chat-input-model-selector"
    ];
    var i, el, text;
    for (i = 0; i < selectors.length; i++) {
      el = document.querySelector(selectors[i]);
      if (!el) { continue; }
      text = extractCleanText(el).trim();
      if (text && text.length > 2 && !/^(model|select|choose)/i.test(text)) {
        return text;
      }
    }
    return "";
  }

  // ─── Last Assistant Message Text ─────────────────────────────────────────

  function getLastAssistantText() {
    // OW v0.8.12 confirmed classes from ResponseMessage.svelte source.
    // querySelectorAll + last index — :last-of-type is broken on class selectors.
    var selectors = [
      ".chat-assistant",           // confirmed: content div class in OW v0.8.12
      "[class*='assistant-message']"
    ];
    var i, els, el, text;
    for (i = 0; i < selectors.length; i++) {
      els = document.querySelectorAll(selectors[i]);
      if (els.length > 0) {
        el = els[els.length - 1];
        text = (el.textContent || "").trim();
        if (text) { return text; }
      }
    }
    return "";
  }

  // ─── Badge Injection ──────────────────────────────────────────────────────

  function injectBadgeIntoItem(el) {
    if (el.getAttribute("data-owui-cost-tagged")) { return; }
    el.setAttribute("data-owui-cost-tagged", "1");

    var text = el.textContent || "";
    var tier = getModelTier(text);
    if (!tier) { return; }

    var info = TIER_LABELS[tier.tier];
    if (!info) { return; }

    var badge = document.createElement("span");
    badge.className = "owui-cost-badge " + info.cssClass;
    badge.textContent = info.text;
    badge.setAttribute("aria-label", info.tooltip);
    badge.setAttribute("aria-hidden", "true");
    attachBadgeTooltip(badge, info.tooltip);

    // Append to the end of the element's last text-bearing child, or to the element itself
    var lastChild = el.lastElementChild || el;
    lastChild.appendChild(badge);
  }

  function scanAndBadgeModelItems() {
    // OW v0.8.12: model listbox uses role="listbox" (bits-ui), items are role="option"
    var selectors = [
      "[role='listbox'] [role='option']",  // confirmed in OW v0.8.12 source
      "[role='option']",                   // fallback without listbox scope
      "[role='listitem'] button",
      "[class*='model-item']",
      "[data-model-id]"
    ];
    var i, items, j;
    for (i = 0; i < selectors.length; i++) {
      items = document.querySelectorAll(selectors[i]);
      if (items.length > 0) {
        for (j = 0; j < items.length; j++) {
          injectBadgeIntoItem(items[j]);
        }
      }
    }
  }

  // Badge on all model selector trigger buttons at the top of the chat.
  // Unlike dropdown items (stable), the trigger text changes on every model switch,
  // so we remove and re-inject on every scan instead of using data-owui-cost-tagged.
  // querySelectorAll handles multiple models selected simultaneously.
  function updateTriggerBadge() {
    var btns = document.querySelectorAll("[id^='model-selector-'][id$='-button']");
    if (!btns.length) { return; }

    var i, btn, existing, rawText, tier, info, badge, flexRow, target, chevron;
    for (i = 0; i < btns.length; i++) {
      btn = btns[i];

      // Remove previously injected badge (it may be inside the flex div now)
      existing = btn.querySelector(".owui-cost-badge");
      if (existing) { existing.parentNode.removeChild(existing); }

      // Use the recursive extractor so nested SVG/badge text is excluded
      rawText = extractCleanText(btn).trim();
      if (!rawText || rawText.length < 2) { continue; }

      tier = getModelTier(rawText);
      if (!tier) { continue; }

      info = TIER_LABELS[tier.tier];
      badge = document.createElement("span");
      badge.className = "owui-cost-badge owui-cost-badge--inline " + info.cssClass;
      badge.textContent = info.text;
      badge.setAttribute("aria-label", info.tooltip);
      badge.setAttribute("aria-hidden", "true");
      attachBadgeTooltip(badge, info.tooltip);

      // OW v0.8.12 DOM: <button id="model-selector-…"> > <div class="flex …">
      //   text-node("model name") + <svg class="…" (ChevronDown)>
      // Appending to the button puts the badge after the block <div> → new line.
      // Insert inside the flex div, before the chevron, to stay on the same row.
      flexRow = btn.querySelector("div");
      target = flexRow || btn;
      chevron = target.querySelector("svg");
      if (chevron) {
        target.insertBefore(badge, chevron);
      } else {
        target.appendChild(badge);
      }
    }
  }

  // ─── Antarctica API ───────────────────────────────────────────────────────
  // Fire-and-forget; returns a promise that always resolves (never rejects externally)

  function fetchEnvironmentalImpact(inputText, outputText, modelName) {
    var tier = getModelTier(modelName);
    var modelId = tier && tier.antarcticaId ? tier.antarcticaId : undefined;

    var now = Date.now() / 1000;
    var inputTokens = estimateTokens(inputText);
    var outputTokens = estimateTokens(outputText);

    // API only accepts "claude" or "chatgpt" — derive from model name
    var platform = /claude/i.test(modelName) ? "claude" : "chatgpt";

    var payload = {
      metrics: [{
        startTime: now - 5,          // approximate: 5s ago
        firstTokenTime: now - 4,
        lastTokenTime: now,
        inputTokens: inputTokens,
        outputTokens: outputTokens,
        inputTextLength: inputText ? inputText.length : inputTokens * 4,
        outputTextLength: outputText ? outputText.length : outputTokens * 4,
        platform: platform,
        calculationMethod: "token"
      }],
      config: {
        calculationMethod: "token",
        location: {
          emissionFactor: DEFAULT_EMISSION_FACTOR,
          wueOffsite: DEFAULT_WUE_OFFSITE
        }
      }
    };
    if (modelId) { payload.metrics[0].modelId = modelId; payload.config.modelId = modelId; }

    // 5-second timeout — prevents a slow/unreachable API from hanging in the background
    var controller = window.AbortController ? new AbortController() : null;
    var timeout = controller
      ? setTimeout(function() { controller.abort(); }, 5000)
      : null;

    return fetch(ANTARCTICA_API, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-AI-Wattch-Client": "extension"
      },
      body: JSON.stringify(payload),
      signal: controller ? controller.signal : undefined
    })
      .then(function(r) { clearTimeout(timeout); return r.ok ? r.json() : null; })
      .then(function(data) {
        if (!data || !data.data || !data.data[0]) { return null; }
        return data.data[0];
      })
      .catch(function() { clearTimeout(timeout); return null; });
  }

  // ─── Nudge Toast ──────────────────────────────────────────────────────────

  function dismissNudge() {
    if (state.nudgeEl && state.nudgeEl.parentNode) {
      state.nudgeEl.parentNode.removeChild(state.nudgeEl);
    }
    state.nudgeEl = null;
  }

  function showNudge(promptText, modelName, impactData) {
    dbg("showNudge called:", { model: modelName, prompt: promptText.slice(0, 60) });
    if (nudgeSuppressed() || nudgeOnCooldown()) {
      dbg("showNudge: blocked — suppressed:", nudgeSuppressed(), "cooldown:", nudgeOnCooldown());
      return;
    }
    var tier = getModelTier(modelName);
    if (!tier || tier.tier < 3) { dbg("showNudge: tier not >= 3, skip:", tier); return; }
    if (!isSimpleQuery(promptText)) { dbg("showNudge: not a simple query, skip"); return; }

    var alternative = findTier1Alternative();

    recordNudgeShown();
    dismissNudge(); // clear any existing nudge

    var toast = document.createElement("div");
    toast.className = "owui-nudge-toast";
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");

    var impactLine = "";
    if (impactData && impactData.energyKWh) {
      var wh = (impactData.energyKWh * 1000).toFixed(3);
      var co2mg = impactData.carbonEmissionsKgCO2e
        ? (impactData.carbonEmissionsKgCO2e * 1000000).toFixed(1)
        : null;
      impactLine = "<div class='owui-nudge-impact'>🌱 ~" + wh + " Wh" +
        (co2mg ? " · " + co2mg + " mg CO₂" : "") + "</div>";
    }

    var altSuggestion = alternative
      ? "A lighter model like <strong>" + alternative + "</strong> might handle it just as well."
      : "A lighter model might handle it just as well — with less energy.";

    toast.innerHTML =
      "<div class='owui-nudge-header'>" +
        "<span class='owui-nudge-icon'>💡</span>" +
        "<span class='owui-nudge-title'>Quick tip</span>" +
        "<button class='owui-nudge-close' aria-label='Dismiss'>&times;</button>" +
      "</div>" +
      "<div class='owui-nudge-body'>" +
        "This looks like a simple query. " + altSuggestion +
      "</div>" +
      impactLine +
      "<div class='owui-nudge-actions'>" +
        (alternative
          ? "<button class='owui-nudge-btn owui-nudge-btn-switch'>Switch model</button>"
          : "") +
        "<button class='owui-nudge-btn owui-nudge-btn-suppress'>Don't remind me</button>" +
      "</div>" +
      "<div class='owui-nudge-credit'>" +
        "Powered by <a href='https://github.com/antarctica-io/ai-wattch' " +
        "target='_blank' rel='noopener noreferrer'>AI Wattch</a>" +
      "</div>";

    // Wire up buttons
    var closeBtn = toast.querySelector(".owui-nudge-close");
    if (closeBtn) { closeBtn.addEventListener("click", dismissNudge); }

    var switchBtn = toast.querySelector(".owui-nudge-btn-switch");
    if (switchBtn) {
      switchBtn.addEventListener("click", (function(targetModel) {
        return function() {
          dismissNudge();
          switchToAlternativeModel(targetModel);
        };
      }(alternative)));
    }

    var suppressBtn = toast.querySelector(".owui-nudge-btn-suppress");
    if (suppressBtn) {
      suppressBtn.addEventListener("click", function() {
        suppressNudgePermanently();
        dismissNudge();
      });
    }

    document.body.appendChild(toast);
    state.nudgeEl = toast;

    // Auto-dismiss
    setTimeout(dismissNudge, NUDGE_AUTODISMISS_MS);
  }

  // ─── Response Completion + Send Detection ────────────────────────────────
  //
  // OW v0.8.12 uses TipTap (ProseMirror) — there is NO textarea.
  // The chat input is a contenteditable div inside #chat-input.
  // The send button is #send-message-button (type="submit", SVG icon, no aria-label).
  //
  // Strategy:
  //   Send:       document-level capture-phase listeners on click and keydown.
  //               - click: walk up from target until id === "send-message-button"
  //               - keydown Enter (not Shift) while focus inside #chat-input
  //               Both capture the ProseMirror text content BEFORE Svelte clears it.
  //   Completion: MutationObserver on document.body with a 2-second stabilization
  //               debounce. Streaming causes continuous DOM changes; 2s of silence
  //               means it has ended.

  // Read the current text from the TipTap ProseMirror editor
  function getChatInputText() {
    var pm = document.querySelector("#chat-input .ProseMirror");
    if (!pm) {
      dbg("getChatInputText: #chat-input .ProseMirror not found, falling back to #chat-input");
      pm = document.getElementById("chat-input");
    }
    var text = pm ? (pm.textContent || "").trim() : "";
    dbg("getChatInputText:", JSON.stringify(text.slice(0, 80)));
    return text;
  }

  function onResponseComplete() {
    if (!conv.awaitingResponse) { dbg("onResponseComplete: not awaiting, skip"); return; }
    conv.awaitingResponse = false;
    clearTimeout(conv.stabilizeTimer);
    conv.stabilizeTimer = null;

    var modelName = conv.pendingModel || readCurrentModelFromDOM();
    var promptText = conv.pendingPrompt;
    var outputText = getLastAssistantText();

    var tier = getModelTier(modelName);
    var simple = isSimpleQuery(promptText);
    var suppressed = nudgeSuppressed();
    var onCooldown = nudgeOnCooldown();
    var shouldNudge = !!(tier && tier.tier >= 3 && simple);

    dbg("onResponseComplete:", {
      model: modelName,
      tier: tier ? tier.tier : null,
      prompt: promptText.slice(0, 60),
      simple: simple,
      shouldNudge: shouldNudge,
      suppressed: suppressed,
      onCooldown: onCooldown
    });

    if (shouldNudge && !suppressed && !onCooldown) {
      // Show immediately — never block on the Antarctica API (may be slow or CORS-blocked)
      showNudge(promptText, modelName, null);
      // Fire API in background; if it responds while the toast is still visible,
      // update the impact line.
      fetchEnvironmentalImpact(promptText, outputText, modelName)
        .then(function(impactData) {
          if (!impactData || !state.nudgeEl) { return; }
          var wh = (impactData.energyKWh * 1000).toFixed(3);
          var co2mg = impactData.carbonEmissionsKgCO2e
            ? (impactData.carbonEmissionsKgCO2e * 1000000).toFixed(1) : null;
          var line = "🌱 ~" + wh + " Wh" + (co2mg ? " · " + co2mg + " mg CO₂" : "");
          // Insert/update impact line before the actions row
          var existing = state.nudgeEl.querySelector(".owui-nudge-impact");
          if (existing) {
            existing.textContent = line;
          } else {
            var actions = state.nudgeEl.querySelector(".owui-nudge-actions");
            if (actions) {
              var el = document.createElement("div");
              el.className = "owui-nudge-impact";
              el.textContent = line;
              actions.parentNode.insertBefore(el, actions);
            }
          }
        });
    } else if (tier && tier.tier >= 3) {
      // Tier 3 but nudge suppressed/cooled — still fire API so it's visible in DevTools
      fetchEnvironmentalImpact(promptText, outputText, modelName).then(function() {});
    }
  }

  // Poll every 300ms for response completion.
  //
  // Why not watch for #send-message-button?
  //   When the prompt is empty after a response, OW shows the Voice mode button
  //   (aria-label="Voice mode") instead of the send button. The send button only
  //   appears when there is text in the input. So "send button reappears" is wrong.
  //
  // Correct signals (either means generating=false):
  //   - button[aria-label="Voice mode"] appears  (prompt empty after response)
  //   - #send-message-button appears              (user typed before response ended)
  //
  // We detect "generating started" by both being absent (stop button is present instead).
  function startCompletionWatcher() {
    dbg("startCompletionWatcher: polling for Voice/Send button to reappear");

    var generatingStarted = false;
    var pollCount = 0;
    var MAX_POLLS = 600; // 3 minutes at 300ms

    function poll() {
      if (!conv.awaitingResponse) { return; }

      var hasVoiceBtn = !!document.querySelector('button[aria-label="Voice mode"]');
      var hasSendBtn  = !!document.getElementById("send-message-button");
      var hasIdleBtn  = hasVoiceBtn || hasSendBtn;

      if (!hasIdleBtn) {
        if (!generatingStarted) {
          dbg("poll: generating started (stop button present) at poll", pollCount);
          generatingStarted = true;
        }
      } else if (generatingStarted) {
        dbg("poll: response complete at poll", pollCount,
            "(voice:", hasVoiceBtn, "send:", hasSendBtn, ")");
        clearTimeout(conv.stabilizeTimer);
        onResponseComplete();
        return;
      }

      pollCount++;
      if (pollCount >= MAX_POLLS) {
        dbg("poll: safety timeout after 3 minutes");
        if (conv.awaitingResponse) { onResponseComplete(); }
        return;
      }
      conv.stabilizeTimer = setTimeout(poll, 300);
    }

    poll();
  }

  function onSendFired(promptText) {
    conv.pendingPrompt = promptText || "";
    conv.pendingModel = readCurrentModelFromDOM();
    conv.awaitingResponse = true;
    clearTimeout(conv.stabilizeTimer);
    dbg("onSendFired:", { prompt: promptText.slice(0, 60), model: conv.pendingModel });
    startCompletionWatcher();
  }

  // ─── MutationObserver Orchestration ──────────────────────────────────────

  var mainObserverPending = false;

  function scheduleMainScan() {
    if (mainObserverPending) { return; }
    mainObserverPending = true;
    requestAnimationFrame(function() {
      mainObserverPending = false;
      scanAndBadgeModelItems();
      updateTriggerBadge();
    });
  }

  function startMainObserver() {
    if (!window.MutationObserver || !document.documentElement) { return; }

    // Badge + trigger badge refresh on any relevant DOM mutation
    var observer = new MutationObserver(scheduleMainScan);
    observer.observe(document.documentElement, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class", "aria-expanded", "aria-selected", "data-value"]
    });

    // ── Send detection via event delegation (capture phase) ──────────────────
    // OW v0.8.12: send button id="send-message-button", chat input is TipTap
    // (#chat-input .ProseMirror). We read text in capture phase before Svelte clears it.

    document.addEventListener("click", function(e) {
      var node = e.target;
      var depth = 0;
      // Log every click so we can confirm the listener is alive
      var ids = [];
      var n = e.target;
      for (var d = 0; d < 6 && n; d++) { if (n.id) { ids.push(n.id); } n = n.parentElement; }
      if (ids.length) { dbg("click: id chain =", ids.join(" > ")); }

      while (node && depth < 6) {
        if (node.id === "send-message-button") {
          dbg("click: send-message-button found — capturing prompt");
          var text = getChatInputText();
          if (text) { onSendFired(text); }
          else { dbg("click: send-message-button found but prompt is empty, skipping"); }
          return;
        }
        node = node.parentElement;
        depth++;
      }
    }, true);

    document.addEventListener("keydown", function(e) {
      if (e.key !== "Enter" || e.shiftKey) { return; }
      var chatInput = document.getElementById("chat-input");
      dbg("keydown Enter: chatInput found =", !!chatInput,
          "activeElement =", document.activeElement && document.activeElement.id);
      if (chatInput && chatInput.contains(document.activeElement)) {
        var text = getChatInputText();
        if (text) { onSendFired(text); }
        else { dbg("keydown: Enter in chat-input but prompt empty, skipping"); }
      }
    }, true);

    // ── Tooltip hide — position-based via mousemove ──────────────────────────
    // Why not mouseleave / mouseover?
    //   The trigger badge is rebuilt on every DOM scan, so the old element's
    //   mouseleave never fires, and mouseover on the new badge immediately
    //   re-shows the tooltip. Position checking is immune to dynamic rebuilds.
    //
    // On every mousemove (only runs when tooltip is visible), we check whether
    // the cursor is inside ANY badge's bounding rect. A 60ms debounce prevents
    // flickering during the ~16ms badge-rebuild cycle.
    var tooltipHideTimer = null;

    function isCursorOverAnyBadge(x, y) {
      var badges = document.querySelectorAll(".owui-cost-badge");
      var i, rect;
      for (i = 0; i < badges.length; i++) {
        rect = badges[i].getBoundingClientRect();
        if (x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom) {
          return true;
        }
      }
      return false;
    }

    document.addEventListener("mousemove", function(e) {
      if (!tooltipEl || tooltipEl.style.display === "none") { return; }
      if (isCursorOverAnyBadge(e.clientX, e.clientY)) {
        clearTimeout(tooltipHideTimer); // still over a badge — cancel pending hide
      } else {
        clearTimeout(tooltipHideTimer);
        tooltipHideTimer = setTimeout(hideBadgeTooltip, 60);
      }
    }, false);
  }

  // ─── Bootstrap ───────────────────────────────────────────────────────────

  function bootstrap() {
    dbg("bootstrap: AI Cost Awareness v15 loaded");
    loadCachedModels();
    fetchAvailableModels();
    scanAndBadgeModelItems();
    updateTriggerBadge();
    startMainObserver();
    dbg("bootstrap: send detection listeners registered");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }

})();
