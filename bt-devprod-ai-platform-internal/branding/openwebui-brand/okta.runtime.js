(function oktaBrandBootstrap() {
  "use strict";

  var BRAND_ATTR = "data-okta-brand";
  var ROLE_ATTR = "data-okta-brand-role";
  var HEADER_ROLE = "header-logo";
  var LOADING_ROLE = "loading-logo";
  var LEGACY_NAME_ROLE = "legacy-webui-name";
  var APP_SWITCHER_SCRIPT_ID = "atko-app-switcher-script";
  var APP_SWITCHER_SCRIPT_URL = "https://atko.ai/atko-app-switcher.js";
  var MIN_SWITCHER_HOST_WIDTH = 120;
  var pending = false;
  var colorSchemeQuery = window.matchMedia
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;

  function isDarkMode() {
    var root = document.documentElement;
    if (!root) {
      return false;
    }
    if (root.classList.contains("dark")) {
      return true;
    }
    if (root.classList.contains("light")) {
      return false;
    }
    if (root.getAttribute("data-theme") === "dark") {
      return true;
    }
    if (root.getAttribute("data-theme") === "light") {
      return false;
    }
    return !!(colorSchemeQuery && colorSchemeQuery.matches);
  }

  function readCssVar(name) {
    if (!document.documentElement || !window.getComputedStyle) {
      return "";
    }
    return window.getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function parseUrl(cssValue) {
    if (!cssValue) {
      return "";
    }
    var match = cssValue.match(/^url\((['"]?)(.*)\1\)$/);
    if (!match || !match[2]) {
      return "";
    }
    return match[2];
  }

  function getLogoSource(role) {
    var dark = isDarkMode();
    if (role === HEADER_ROLE) {
      return parseUrl(readCssVar(dark ? "--okta-aura-dark" : "--okta-aura-light"));
    }
    return parseUrl(readCssVar(dark ? "--okta-aura-dark" : "--okta-aura-light"));
  }

  function isInsideContent(image) {
    var node = image.parentElement;
    while (node && node !== document.body) {
      var tag = node.tagName;
      if (tag === "PRE" || tag === "CODE" || tag === "ARTICLE") {
        return true;
      }
      var cls = (node.className || "").toString().toLowerCase();
      var id = (node.id || "").toLowerCase();
      var combined = cls + " " + id;
      if (/(chat|message|source|citation|result|markdown|prose|content-body)/.test(combined)) {
        return true;
      }
      node = node.parentElement;
    }
    return false;
  }

  function isLogoCandidate(image) {
    if (!image || image.tagName !== "IMG") {
      return false;
    }

    if (isInsideContent(image)) {
      return false;
    }

    var combined = [
      image.getAttribute("src") || "",
      image.getAttribute("alt") || "",
      image.getAttribute("title") || "",
      image.className || "",
      image.id || ""
    ]
      .join(" ")
      .toLowerCase();

    return /(open.?webui|webui|logo|splash)/.test(combined);
  }

  function inTopLeft(rect) {
    return rect.top <= 140 && rect.left <= 320 && rect.width >= 14 && rect.height >= 14;
  }

  function inCenter(rect) {
    var centerX = rect.left + rect.width / 2;
    var centerY = rect.top + rect.height / 2;
    var deltaX = Math.abs(centerX - window.innerWidth / 2);
    var deltaY = Math.abs(centerY - window.innerHeight / 2);
    return deltaX <= window.innerWidth * 0.25 && deltaY <= window.innerHeight * 0.3;
  }

  function setImageRole(image, role) {
    image.setAttribute(ROLE_ATTR, role);
    if (role === HEADER_ROLE && !image.getAttribute("alt")) {
      image.setAttribute("alt", "Okta");
    }
    if (role === LOADING_ROLE && !image.getAttribute("alt")) {
      image.setAttribute("alt", "Loading");
    }
  }

  function findPreferredHeaderLogo() {
    var selectors = [
      "img.sidebar-new-chat-icon",
      'a[href="/"] img',
      'a[href="/chat"] img',
      'img[alt*="Open WebUI" i]',
      'img[src*="open-webui" i]',
      'img[src*="openwebui" i]'
    ];

    // No geometry gate here: with the sidebar collapsed (the v0.11.0 default) this image
    // measures 0x0, and gating on the rect left the upstream favicon in place. The
    // selectors are specific enough on their own; inTopLeft() still guards the generic
    // sweep in discoverLogoRoles().
    var i;
    for (i = 0; i < selectors.length; i += 1) {
      var image = document.querySelector(selectors[i]);
      if (!image || image.tagName !== "IMG" || isInsideContent(image)) {
        continue;
      }
      return image;
    }
    return null;
  }

  function findPreferredLoadingLogo() {
    var selectors = [
      '#splash-screen img',
      '[class*="loading"] img',
      '[id*="loading"] img',
      'img[alt*="loading" i]'
    ];

    var i;
    for (i = 0; i < selectors.length; i += 1) {
      var image = document.querySelector(selectors[i]);
      if (!image || image.tagName !== "IMG") {
        continue;
      }
      var rect = image.getBoundingClientRect();
      if (inCenter(rect)) {
        return image;
      }
    }
    return null;
  }

  function discoverLogoRoles() {
    if (!document.body) {
      return;
    }

    var headerLogo = findPreferredHeaderLogo();
    if (headerLogo) {
      setImageRole(headerLogo, HEADER_ROLE);
    }

    var loadingLogo = findPreferredLoadingLogo();
    if (loadingLogo) {
      setImageRole(loadingLogo, LOADING_ROLE);
    }

    var images = document.querySelectorAll("img");
    var i;
    for (i = 0; i < images.length; i += 1) {
      var image = images[i];
      if (image.getAttribute(ROLE_ATTR) === HEADER_ROLE || image.getAttribute(ROLE_ATTR) === LOADING_ROLE) {
        continue;
      }
      if (!isLogoCandidate(image)) {
        continue;
      }

      var rect = image.getBoundingClientRect();
      if (inTopLeft(rect)) {
        setImageRole(image, HEADER_ROLE);
        continue;
      }
      if (inCenter(rect)) {
        setImageRole(image, LOADING_ROLE);
      }
    }
  }

  function applyLogoByRole(role) {
    var source = getLogoSource(role);
    if (!source) {
      return;
    }

    var selector = 'img[' + ROLE_ATTR + '="' + role + '"]';
    var images = document.querySelectorAll(selector);
    var i;
    for (i = 0; i < images.length; i += 1) {
      var image = images[i];
      if (image.getAttribute("src") !== source) {
        image.setAttribute("src", source);
      }
      if (image.hasAttribute("srcset")) {
        image.setAttribute("srcset", source);
      }
    }
  }

  function ensureAppSwitcherScript() {
    if (window.customElements && window.customElements.get("atko-app-switcher")) {
      return;
    }
    if (document.getElementById(APP_SWITCHER_SCRIPT_ID)) {
      return;
    }

    var script = document.createElement("script");
    script.id = APP_SWITCHER_SCRIPT_ID;
    script.src = APP_SWITCHER_SCRIPT_URL;
    script.async = true;
    document.head.appendChild(script);
  }

  function normalizeText(value) {
    return (value || "").replace(/\s+/g, " ").trim();
  }

  function isLegacyWebUIName(element, headerLogo, switcher) {
    if (!element || element.nodeType !== 1) {
      return false;
    }
    if (element === headerLogo || element === switcher || element.contains(switcher) || element.contains(headerLogo)) {
      return false;
    }

    var text = normalizeText(element.textContent).toLowerCase();
    var label = normalizeText(element.getAttribute("aria-label")).toLowerCase();
    var title = normalizeText(element.getAttribute("title")).toLowerCase();
    return text === "open webui" || text === "openwebui" || label === "open webui" || title === "open webui";
  }

  function markLegacyName(element) {
    element.setAttribute(ROLE_ATTR, LEGACY_NAME_ROLE);
    element.setAttribute("aria-hidden", "true");
  }

  function hideLegacyWebUIName(parent, insertionTarget, headerLogo, switcher) {
    var i;

    // Upstream renders WEBUI_NAME as id="sidebar-webui-name" (Sidebar.svelte). Its text is
    // whatever WEBUI_NAME is set to (ours is chat.atko.ai), so the text heuristic below never
    // catches it — match the element itself and hide it, since the switcher shows the app name.
    var nameNodes = parent.querySelectorAll(
      '#sidebar-webui-name, .sidebar-webui-name, [class*="sidebar-webui-name"]'
    );
    for (i = 0; i < nameNodes.length; i += 1) {
      var nameNode = nameNodes[i];
      if (nameNode === insertionTarget || nameNode.contains(switcher) || nameNode.contains(headerLogo)) {
        continue;
      }
      markLegacyName(nameNode);
    }

    var candidates = [];
    var children = parent.children || [];
    for (i = 0; i < children.length; i += 1) {
      candidates.push(children[i]);
    }

    var namedElements = parent.querySelectorAll('[aria-label="Open WebUI"], [title="Open WebUI"]');
    for (i = 0; i < namedElements.length; i += 1) {
      candidates.push(namedElements[i]);
    }

    for (i = 0; i < candidates.length; i += 1) {
      var candidate = candidates[i];
      if (candidate === insertionTarget) {
        continue;
      }
      if (isLegacyWebUIName(candidate, headerLogo, switcher)) {
        markLegacyName(candidate);
      }
    }
  }

  function markAppSwitcherEscapePath(parent) {
    var node = parent;
    while (node && node !== document.body && node.nodeType === 1) {
      if (node.getAttribute("data-okta-app-switcher-escape") !== "true") {
        node.setAttribute("data-okta-app-switcher-escape", "true");
      }
      node = node.parentElement;
    }
  }

  function removeAppSwitcher(switcher) {
    var host = switcher.closest('[data-okta-app-switcher-host="true"]');
    if (host) {
      host.removeAttribute("data-okta-app-switcher-host");
    }
    if (switcher.parentNode) {
      switcher.parentNode.removeChild(switcher);
    }
  }

  function ensureAppSwitcher() {
    var existing = document.querySelector('atko-app-switcher[data-okta-app-switcher="chat"]');
    var headerLogo = document.querySelector('img[' + ROLE_ATTR + '="' + HEADER_ROLE + '"]');
    if (!headerLogo) {
      return;
    }

    var anchor = headerLogo.closest('a[href="/"], a[href="/chat"], a[href]');
    var insertionTarget = anchor || headerLogo;
    var parent = insertionTarget.parentElement;
    if (!parent) {
      return;
    }

    // The collapsed sidebar rail is ~40px wide; the switcher needs a real header row or it
    // renders clipped. Pull it back out when the sidebar collapses, re-insert when it opens.
    if (parent.clientWidth > 0 && parent.clientWidth < MIN_SWITCHER_HOST_WIDTH) {
      if (existing) {
        removeAppSwitcher(existing);
      }
      return;
    }

    markAppSwitcherEscapePath(parent);

    if (existing) {
      parent.setAttribute("data-okta-app-switcher-host", "true");
      hideLegacyWebUIName(parent, insertionTarget, headerLogo, existing);
      return;
    }

    ensureAppSwitcherScript();

    var switcher = document.createElement("atko-app-switcher");
    switcher.setAttribute("current-app-id", "chat");
    switcher.setAttribute("data-okta-app-switcher", "chat");
    switcher.setAttribute("menu-align", "left");

    parent.setAttribute("data-okta-app-switcher-host", "true");
    parent.insertBefore(switcher, insertionTarget.nextSibling);
    hideLegacyWebUIName(parent, insertionTarget, headerLogo, switcher);
  }

  function applyBranding() {
    if (!document.documentElement) {
      return;
    }
    document.documentElement.setAttribute(BRAND_ATTR, "enabled");
    discoverLogoRoles();
    applyLogoByRole(HEADER_ROLE);
    applyLogoByRole(LOADING_ROLE);
    ensureAppSwitcher();
  }

  function scheduleApply() {
    if (pending) {
      return;
    }
    pending = true;
    window.requestAnimationFrame(function onFrame() {
      pending = false;
      applyBranding();
    });
  }

  function startObserver() {
    if (!window.MutationObserver || !document.documentElement) {
      return;
    }

    var observer = new MutationObserver(scheduleApply);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "data-theme"],
      childList: true,
      subtree: true
    });

    if (colorSchemeQuery) {
      if (typeof colorSchemeQuery.addEventListener === "function") {
        colorSchemeQuery.addEventListener("change", scheduleApply);
      } else if (typeof colorSchemeQuery.addListener === "function") {
        colorSchemeQuery.addListener(scheduleApply);
      }
    }
  }

  function bootstrap() {
    applyBranding();
    startObserver();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
    return;
  }

  bootstrap();
})();
