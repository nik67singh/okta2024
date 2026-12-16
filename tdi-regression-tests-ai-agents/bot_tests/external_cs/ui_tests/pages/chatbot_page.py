"""Page Object: Chat widget interactions for External CS bot.

Handles all shadow DOM interactions with the chatbot widget:
  - Wait for widget to load
  - Open chat
  - Accept Terms & Conditions
  - Send a message
  - Capture bot response
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.async_api import Page
from playwright.async_api import TimeoutError as PWTimeout


# Hides the OneTrust cookie banner on every page of a browser context. Apply once per context,
# before its first page: `await ctx.add_init_script(HIDE_COOKIE_BANNER_JS)`.
#
# Why hide instead of dismissing (measured 2026-09-28, support.trexcloud.com):
#   - The banner is geo-targeted. CI runs in us-west-2 (Oregon), where it has NO accept
#     button — only 'Cookie Settings' and a close X — so _COOKIE_ACCEPT_SELS never matches.
#     From India there is no banner at all, which is why local runs never saw it.
#   - Clicking the X does not stick: it sets no OneTrust cookie, and the banner came back on
#     a reload in the same context. These tests navigate a lot (SSO login, the 'Enable access'
#     redirect, test_06's round-trip), so it would have to be dismissed again after each one.
#   - It can render AFTER the widget has laid out, covering the widget's input row. A pointer
#     click there lands on the banner: that is what made test_14 fail with "stop message did
#     not appear".
# An init script runs before the site's own scripts on every navigation, so the banner can
# never cover anything, however late it renders. Hiding it is not consenting to anything.
HIDE_COOKIE_BANNER_JS = """(() => {
  const hide = () => {
    const style = document.createElement('style');
    style.textContent = '#onetrust-consent-sdk { display: none !important; }';
    (document.head || document.documentElement).appendChild(style);
  };
  if (document.documentElement) hide();
  else document.addEventListener('DOMContentLoaded', hide);
})();"""


class ChatbotTimeoutError(Exception):
    """Raised when capture_response exhausts its polling window with no stable reply."""


class ChatbotPage:
    """Interacts with the External CS chatbot widget (shadow DOM)."""

    def __init__(self, page: Page, screenshot_dir: Path):
        self.page = page
        self.screenshot_dir = screenshot_dir

    def _screenshot_path(self, name: str) -> str:
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        return str(self.screenshot_dir / f"{name}.png")

    # The 'Allow' control on the SF authorization page is an <input type="submit"
    # title="Allow" value=" Allow ">. 'Deny' shares name="save", so we match on
    # title / value substring (case-insensitive) — never name alone.
    _ALLOW_SELECTOR = "input[title='Allow'], input[type='submit'][value*='Allow' i]"

    async def _dismiss_oauth_consent(self) -> bool:
        """Approve the Salesforce 'Allow Access?' authorization page if it appears.

        Clicking the chat launcher can bounce the WHOLE page (light DOM) to
        .../RemoteAccessAuthorizationPage.apexp — a Salesforce connected-app OAuth
        approval — when the SF session was reset. The widget's shadow DOM is gone
        until we approve. This is INTERMITTENT: it may not appear on a given run.

        Conditional + idempotent: returns False (no-op) unless the 'Allow' control is
        actually present, so the normal flow is untouched when the page doesn't show.
        On approval it clicks 'Allow', waits for the redirect back to the support
        landing page (/help/s/) to settle, and returns True.
        """
        try:
            present = await self.page.evaluate(
                "(sel) => !!document.querySelector(sel)", self._ALLOW_SELECTOR
            )
        except Exception:
            present = False
        if not present:
            return False  # authorization page not shown — resume the normal flow

        print("  [chatbot] 'Allow Access?' authorization page — clicking Allow", flush=True)
        try:
            await self.page.locator(self._ALLOW_SELECTOR).first.click(timeout=5_000)
        except Exception:
            try:  # fall back to an in-page submit click if actionability fails
                await self.page.evaluate(
                    "(sel) => { const el = document.querySelector(sel); if (el) el.click(); }",
                    self._ALLOW_SELECTOR,
                )
            except Exception:
                return False

        # Wait for the redirect back to the support landing page and let it stabilise.
        try:
            await self.page.wait_for_url("**/help/s/**", timeout=30_000)
        except Exception:
            try:  # some hops settle off the auth page without matching /help/s/ exactly
                await self.page.wait_for_url(
                    lambda u: "RemoteAccessAuthorizationPage" not in u and "/secur/" not in u,
                    timeout=30_000,
                )
            except Exception:
                pass
        try:
            await self.page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass
        await self.page.wait_for_timeout(2_000)
        print(f"  [chatbot] authorization approved → {self.page.url}", flush=True)
        return True

    # Message-box selectors (shared by send_message and the re-open flow below).
    _INPUT_SEL = (
        "#chat-widget-container input[placeholder*='message' i],"
        "#chat-widget-container input[placeholder*='type' i],"
        "#chat-widget-container textarea,"
        "#chat-widget-container input[type='text']"
    )
    _OPEN_LAUNCHER_SEL = '#chat-widget-container button[aria-label="Open chat"]'

    async def _grant_account_access(self, *, allow_navigation: bool = False) -> bool:
        """Grant account access. There are TWO variants with OPPOSITE semantics.

        A signed-in user must grant the agent access to "profile, cases, and org data"
        before it will answer account-specific questions (this suite asks "Are there any
        open cases for me?"). Both variants are distinct from the Salesforce OAuth 'Allow
        Access?' page (_dismiss_oauth_consent) and from the returning-user 'Start the
        Conversation' gate (_start_conversation_if_present).

        (1) In-widget Enable/Deny PAIR — renders inside the widget, does NOT navigate, so
            it is safe to call from poll loops. Pinned by the PAIR ('Deny' is unique to it,
            so we never match the 'Accept Terms of Service' button).

        (2) Header 'Enable access' — this is NOT an in-widget control. Measured 2026-08-24
            (host is env-specific; the path is the stable part):

                tag=A  href=<agents-api-host>/api/v1/auth/start  target=None

            An anchor with no target, so clicking it navigates the WHOLE TAB through an
            OAuth handshake and destroys the widget. It therefore needs the same
            navigate-then-recover handling as _start_conversation_if_present, and it must
            NOT be clicked from inside a poll loop — doing so pulls the page out from under
            the caller. Observed symptom when it was treated as inline: send_message
            returned 'no-input' (message never sent) while capture_response happily
            returned the post-navigation greeting as if it were a reply.

        Conditional + idempotent: no-op (returns False) unless a consent is showing.
        With allow_navigation=False (the default, for poll loops) variant (2) is left
        alone and False is returned; call once with allow_navigation=True before polling.
        """
        buttons = self.page.locator("#chat-widget-container button")
        enable = buttons.filter(has_text="Enable").first
        deny = buttons.filter(has_text="Deny").first
        inline = True
        try:
            if await deny.count() == 0 or await enable.count() == 0:
                # In-widget Enable/Deny pair absent → the header 'Enable access' anchor.
                inline = False
                enable = (
                    self.page.locator("#chat-widget-container a, #chat-widget-container button")
                    .filter(has_text="Enable access")
                    .first
                )
                if await enable.count() == 0:
                    return False    # neither consent variant shown — leave the normal flow untouched
        except Exception:
            return False

        if not inline:
            if not allow_navigation:
                # Poll-loop caller: navigating here would destroy the widget mid-poll.
                # send_message settles this variant once, before it starts polling.
                return False
            return await self._grant_account_access_via_navigation(enable)

        print("  [chatbot] 'Allow account access?' in-widget consent — clicking Enable", flush=True)
        try:
            await enable.click(timeout=5_000)
        except Exception:
            try:
                await enable.evaluate("(el) => el.click()")
            except Exception:
                return False
        await self.page.wait_for_timeout(1_500)
        print("  [chatbot] account access granted (in-widget, no navigation)", flush=True)
        return True

    async def _grant_account_access_via_navigation(self, link) -> bool:
        """Click the header 'Enable access' anchor and recover from the navigation it causes.

        Mirrors _start_conversation_if_present: await the navigation, let it settle, log what
        actually happened (so the behaviour stays evidenced rather than assumed), then re-open
        the widget and re-clear T&C so the message box renders again.

        The nested _grant_account_access() calls inside open_chat()/accept_terms() default to
        allow_navigation=False, so this cannot recurse.
        """
        url_before = self.page.url
        href = None
        try:
            href = await link.get_attribute("href")
        except Exception:
            pass
        print(f"  [chatbot] header 'Enable access' consent — navigating (href={href})", flush=True)

        navigated = False
        try:
            async with self.page.expect_navigation(wait_until="domcontentloaded", timeout=20_000):
                try:
                    await link.click(timeout=5_000)
                except Exception:
                    await link.evaluate("(el) => el.click()")
            navigated = True
        except Exception:
            await self.page.wait_for_timeout(2_000)  # no navigation captured — settle anyway
        try:
            await self.page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            pass

        launcher = await self.page.locator(self._OPEN_LAUNCHER_SEL).count()
        has_input = await self.page.locator(self._INPUT_SEL).first.count()
        print(
            f"  [chatbot] [validate] Enable-access → navigated={navigated} | "
            f"url {url_before} → {self.page.url} | widget_closed(launcher_present)={launcher > 0} | "
            f"input_present={has_input > 0}",
            flush=True,
        )

        # Widget survived and is already usable → nothing to recover.
        if has_input and not launcher:
            return True

        print("  [chatbot] re-opening chat after Enable-access navigation", flush=True)
        await self.wait_for_widget()
        await self.open_chat()
        await self.accept_terms()
        await self.ensure_chat_open_after_tc()
        return True

    async def _start_conversation_if_present(self, max_rounds: int = 3) -> bool:
        """Handle the returning-user 'Welcome back — Start the Conversation' gate.

        Unlike the in-widget Accept/Deny consent, clicking 'Start the Conversation' RELOADS
        the page and CLOSES the widget (observed by Nikhil; confirmed by the [validate] log
        below). So it must NOT be clicked inside a tight poll loop — a re-click mid-reload
        just collapses the widget. We click it once, wait for the reload to settle, then —
        if the widget closed — RE-OPEN it and re-clear T&C / consent so the message box
        renders. Bounded to `max_rounds` in case the gate re-appears after the reload.
        Returns True if it acted (a gate was present at least once).
        """
        acted = False
        for _round in range(max_rounds):
            start = (
                self.page.locator("#chat-widget-container button")
                .filter(has_text="Start the Conversation")
                .first
            )
            try:
                if await start.count() == 0:
                    break  # gate not showing — done
            except Exception:
                break
            acted = True
            url_before = self.page.url
            print(f"  [chatbot] 'Welcome back' gate — clicking Start the Conversation (round {_round + 1})", flush=True)

            # Clicking this reloads the page; capture whether a navigation actually fires so
            # the observation is validated in the log rather than assumed.
            navigated = False
            try:
                async with self.page.expect_navigation(wait_until="domcontentloaded", timeout=10_000):
                    try:
                        await start.click(timeout=5_000)
                    except Exception:
                        await start.evaluate("(el) => el.click()")
                navigated = True
            except Exception:
                await self.page.wait_for_timeout(2_000)  # no navigation captured — settle anyway
            try:
                await self.page.wait_for_load_state("networkidle", timeout=15_000)
            except Exception:
                pass

            launcher = await self.page.locator(self._OPEN_LAUNCHER_SEL).count()
            has_input = await self.page.locator(self._INPUT_SEL).first.count()
            print(
                f"  [chatbot] [validate] Start CTA → reload/navigated={navigated} | "
                f"url {url_before} → {self.page.url} | widget_closed(launcher_present)={launcher > 0} | "
                f"input_present={has_input > 0}",
                flush=True,
            )

            # Chat already usable inline (no reload / widget stayed open) → nothing to do.
            if has_input and not launcher:
                break

            # Widget closed by the reload → re-open it and re-clear T&C / consent so the
            # input renders, then loop to catch the gate re-appearing.
            print("  [chatbot] re-opening chat after Start-the-Conversation reload", flush=True)
            await self.wait_for_widget()
            await self.open_chat()
            await self.accept_terms()
            await self.ensure_chat_open_after_tc()
            await self._grant_account_access()
        return acted

    async def wait_for_widget(self) -> str:
        """Wait for the chat widget launcher to become visible. Returns 'ready' or 'timeout'.

        The current bot deployment uses a CLOSED shadow root — container.shadowRoot
        always returns null from JavaScript, so page.evaluate() can never detect it.
        Playwright's native locator pierces closed shadow roots via CDP (Chrome DevTools
        Protocol), so we use it here as the primary detection mechanism.
        The JS shadowRoot check is kept as a secondary path for open-shadow deployments.
        """
        print("  [chatbot] Waiting for widget to load …", flush=True)
        # Post-login interstitials keep the widget from rendering; clear them first or the
        # poll below just times out. Idempotent and a no-op when none are present.
        await self.dismiss_site_interstitials()
        status = "timeout"

        # Primary: Playwright native locator — works for both open and closed shadow roots.
        try:
            await self.page.locator(
                '#chat-widget-container button[aria-label="Open chat"]'
            ).first.wait_for(state="visible", timeout=60_000)
            status = "ready"
        except Exception:
            # Secondary fallback: JS shadowRoot check (open shadow deployments)
            try:
                js_status = await self.page.evaluate("""() => {
                    return new Promise((resolve) => {
                        let attempts = 0;
                        const interval = setInterval(() => {
                            attempts++;
                            const container = document.querySelector('#chat-widget-container');
                            if (container && container.shadowRoot) {
                                clearInterval(interval); resolve('ready');
                            } else if (attempts > 10) {
                                clearInterval(interval); resolve('timeout');
                            }
                        }, 500);
                    });
                }""")
                status = js_status
            except Exception:
                pass

        print(f"  [chatbot] Widget status: {status}", flush=True)
        await self.page.screenshot(path=self._screenshot_path("01_before_click"))
        return status

    # ── Post-login site interstitials ────────────────────────────────────────────
    # These sit on the support page, OUTSIDE #chat-widget-container, and are unrelated to
    # the in-widget T&C that accept_terms() handles.
    _FEEDBACK_CLOSE_SELS = (
        '[role="dialog"]:has-text("Share Your Feedback") button[aria-label="Close"]',
        '[aria-modal="true"]:has-text("Share Your Feedback") button[aria-label="Close"]',
        'button[aria-label="Cancel and close"]',
    )
    _COOKIE_ACCEPT_SELS = (
        "#onetrust-accept-btn-handler",
        'button:has-text("Allow All Cookies")',
    )
    # ── Okta Support Center registration gate (Salesforce Lightning / SLDS) ──────
    # Appears after a UAT refresh: until the agreement is accepted, an SLDS modal backdrop
    # covers the page, so EVERY element in #chat-widget-container reports visible=False with
    # no bounding box and wait_for_widget times out on a widget that is actually present.
    #
    # DOM measured 2026-08-25 (support.trexcloud.com):
    #   <label class="slds-checkbox">
    #     <div class="agreement-checkbox checkbox">
    #       <input type="checkbox" name="agreement" style>   <- hidden by SLDS CSS
    #       <div class="slds-checkbox_faux"></div>           <- the real click target
    #     <label class="terms-agreement-text">I agree to the terms and conditions…</label>
    #   <button>Continue</button>                            <- disabled until ticked
    #   <div class="slds-backdrop slds-backdrop_open">       <- the occluding backdrop
    #
    # Locator.check() fails here ("element is not visible") because it targets the hidden
    # input; SLDS requires clicking the faux element or the wrapping label instead.
    _GATE_CHECKBOX = 'input[type="checkbox"][name="agreement"]'
    _GATE_CLICK_TARGETS = (
        "label.slds-checkbox .slds-checkbox_faux",
        "label.slds-checkbox",
        "label.terms-agreement-text",
    )
    _GATE_CONTINUE = 'button:has-text("Continue")'
    _GATE_BACKDROP = ".slds-backdrop_open"

    async def accept_registration_gate(self) -> str:
        """Accept the Support Center registration agreement so the page becomes usable.

        Returns 'no-gate' when the screen is not showing, 'accepted' on success, or a short
        reason string. Never raises — callers treat anything other than 'accepted' as
        "the gate is still up" and let the widget check fail with its own message.
        """
        try:
            cb = self.page.locator(self._GATE_CHECKBOX).first
            if await cb.count() == 0:
                return "no-gate"
        except Exception:
            return "no-gate"

        print("  [chatbot] Support Center registration gate detected — accepting", flush=True)
        if not await cb.is_checked():
            for sel in self._GATE_CLICK_TARGETS:
                try:
                    loc = self.page.locator(sel).first
                    if await loc.count() and await loc.is_visible():
                        await loc.click(timeout=5_000)
                        await self.page.wait_for_timeout(400)
                        if await cb.is_checked():
                            print(f"  [chatbot] agreement ticked via {sel}", flush=True)
                            break
                except Exception:
                    continue
            else:
                # Last resort: tick the hidden input directly and fire the events LWC needs.
                try:
                    await cb.evaluate(
                        "el => { el.checked = true;"
                        " el.dispatchEvent(new Event('input', {bubbles:true}));"
                        " el.dispatchEvent(new Event('change', {bubbles:true})); }"
                    )
                    print("  [chatbot] agreement ticked via JS fallback", flush=True)
                except Exception as exc:
                    return f"could-not-tick ({type(exc).__name__})"

        if not await cb.is_checked():
            return "checkbox-would-not-tick"

        # Continue enables only once the agreement is ticked.
        for _ in range(20):  # ~10s
            try:
                btn = self.page.locator(self._GATE_CONTINUE).first
                if await btn.count() and await btn.is_visible() and not await btn.is_disabled():
                    await btn.click(timeout=5_000)
                    break
            except Exception:
                pass
            await self.page.wait_for_timeout(500)
        else:
            return "continue-never-enabled"

        # The gate is only really cleared once the modal backdrop goes away.
        for _ in range(40):  # ~20s
            try:
                if await self.page.locator(self._GATE_BACKDROP).count() == 0:
                    print("  [chatbot] registration gate cleared (backdrop gone)", flush=True)
                    return "accepted"
            except Exception:
                pass
            await self.page.wait_for_timeout(500)
        return "clicked-continue-but-backdrop-remains"

    async def dismiss_site_interstitials(self, poll_s: int = 8) -> str:
        """Dismiss the cookie banner and feedback survey that block the widget rendering.

        Measured on UAT 2026-08-25 (support.trexcloud.com, authenticated as ca):

            after login                   launcher=0, container children = []
            after closing feedback modal  launcher=1  <- the widget only renders once the
                                                         survey modal is gone

        POLLED, not single-shot: the modal renders a beat AFTER the page settles, so a
        one-off attempt immediately after login finds nothing and the widget never appears.

        Deliberately does NOT touch the Okta Support Center registration / Terms-of-Service
        gate. That gate hides the launcher (display:none) until accepted, but accepting it
        agrees to legal terms on the account's behalf, so it is handled once by the
        beacon_chat fixture behind EXTERNAL_CS_ACCEPT_TERMS=1 — before the readiness check,
        because the gate is what makes the launcher invisible. An earlier attempt to accept
        it here failed anyway: the checkbox is styled and not visible, so .check() times
        out; accept_terms() succeeds because it clicks in-page.

        Returns a summary for the log. Never raises — absence is the normal case.
        """
        did: list[str] = []
        pending = {"cookie-banner": self._COOKIE_ACCEPT_SELS,
                   "feedback-modal": self._FEEDBACK_CLOSE_SELS}
        widget = self.page.locator('#chat-widget-container button[aria-label="Open chat"]').first
        for _ in range(poll_s * 2):  # 500ms polls
            # If the widget launcher exists, interstitials are no longer preventing rendering.
            try:
                if await widget.count():
                    break
            except Exception:
                pass
            for what in list(pending):
                for sel in pending[what]:
                    try:
                        loc = self.page.locator(sel).first
                        if await loc.count() and await loc.is_visible():
                            await loc.click(timeout=5_000)
                            await self.page.wait_for_timeout(1_000)
                            did.append(what)
                            pending.pop(what, None)
                            break
                    except Exception:
                        continue  # next selector; absence is normal
            if not pending:
                break
            await self.page.wait_for_timeout(500)

        summary = ", ".join(did) if did else "none present"
        if did:
            print(f"  [chatbot] site interstitials dismissed: {summary}", flush=True)
        return summary

    async def _click_open_launcher(self) -> str:
        """Click the 'Open chat' launcher. Returns 'clicked', 'already-open', or error.

        Uses Playwright's native locator as primary (pierces closed shadow roots via CDP).
        Falls back to JS evaluate for open shadow root deployments.
        """
        # Primary: native locator (works for closed shadow roots)
        try:
            input_loc = self.page.locator(
                '#chat-widget-container input[type="checkbox"],'
                '#chat-widget-container input[placeholder],'
                '#chat-widget-container textarea'
            ).first
            if await input_loc.count() > 0 and await input_loc.is_visible():
                return "already-open"

            # wait_for_widget() (fixture setup) confirms this same selector via an actively
            # polled .wait_for(), moments before this runs — but this check was a one-shot
            # count()/is_visible() with no retry. Observed once (2026-09-04): wait_for_widget
            # logged "ready" and the very next screenshot showed no launcher on the page at
            # all, so this fell straight through to the shadow-root fallback (which can never
            # work on this closed-shadow deployment — see wait_for_widget's docstring). A short
            # bounded wait absorbs that gap without masking a genuinely absent launcher.
            btn = self.page.locator(
                '#chat-widget-container button[aria-label="Open chat"]'
            ).first
            try:
                await btn.wait_for(state="visible", timeout=5_000)
                await btn.click()
                return "clicked"
            except PWTimeout:
                pass
        except Exception as exc:
            if "Execution context was destroyed" in str(exc) or "navigation" in str(exc).lower():
                return "navigating"

        # Fallback: JS evaluate for open shadow root deployments
        result = "no-button"
        for _ in range(15):  # ~7.5s
            try:
                result = await self.page.evaluate("""() => {
                    const root = document.querySelector('#chat-widget-container')?.shadowRoot;
                    if (!root) return 'no-shadow-root';
                    const btn = root.querySelector('button[aria-label="Open chat"]');
                    if (btn) { btn.click(); return 'clicked'; }
                    if (root.querySelector('input[type="checkbox"], input[placeholder*="message" i], input[placeholder*="type" i], textarea')) {
                        return 'already-open';
                    }
                    return 'no-button';
                }""")
            except Exception as exc:
                if "Execution context was destroyed" in str(exc) or "navigation" in str(exc).lower():
                    return "navigating"
                else:
                    raise
            if result in ("clicked", "already-open"):
                break
            await self.page.wait_for_timeout(500)
        return result

    async def open_chat(self) -> str:
        """Open the chat panel. Returns 'clicked', 'already-open', or an error.

        Clicking the launcher can INTERMITTENTLY bounce the page to the Salesforce
        'Allow Access?' authorization page (only when the SF session was reset). If
        that happens we approve it, wait for the redirect back to /help/s/, and
        re-open the chat. When it doesn't appear (the common case) the flow resumes
        unchanged.
        """
        print("  [chatbot] Opening chat …", flush=True)
        result = await self._click_open_launcher()
        print(f"  [chatbot] open result: {result}", flush=True)
        await self.page.wait_for_timeout(2_000)

        # Conditional: only fires if the 'Allow Access?' page actually appeared after
        # the click. On approval the widget reloads, so re-open the chat once back.
        if await self._dismiss_oauth_consent():
            result = await self._click_open_launcher()
            print(f"  [chatbot] re-open after authorization: {result}", flush=True)
            await self.page.wait_for_timeout(2_000)

        # Signed-in users get the in-widget 'Allow account access?' consent on open.
        await self._grant_account_access()

        await self.page.screenshot(path=self._screenshot_path("02_chat_opened"))
        return result

    async def accept_terms(self) -> str:
        """Accept Terms of Service via React-controlled checkbox + button. Returns status.

        Uses Playwright native locators (pierces closed shadow roots via CDP).
        Polls for ~30s for: checkbox present → accept it, input present → already passed,
        Open-chat button → widget collapsed, re-click it.
        """
        print("  [chatbot] Waiting for Terms of Service to render …", flush=True)

        _checkbox_sel = '#chat-widget-container input[type="checkbox"]'
        _input_sel = (
            '#chat-widget-container input[placeholder*="message" i],'
            '#chat-widget-container input[placeholder*="type" i],'
            '#chat-widget-container textarea'
        )
        _open_btn_sel = '#chat-widget-container button[aria-label="Open chat"]'

        state = "timeout"
        for _ in range(60):  # ~30s at 500ms intervals
            try:
                if await self.page.locator(_checkbox_sel).first.count() > 0:
                    state = "checkbox"
                    break
                if await self.page.locator(_input_sel).first.count() > 0:
                    state = "input-ready"
                    break
                open_btn = self.page.locator(_open_btn_sel).first
                if await open_btn.count() > 0 and await open_btn.is_visible():
                    await open_btn.click()
                    state = "reopened"
            except Exception as exc:
                if "Execution context was destroyed" in str(exc) or "navigation" in str(exc).lower():
                    state = "navigating"
                else:
                    raise
            if state in ("checkbox", "input-ready"):
                break
            await self._dismiss_oauth_consent()
            await self._grant_account_access()
            await self.page.wait_for_timeout(500)
        print(f"  [chatbot] T&C poll result: {state}", flush=True)

        if state != "checkbox":
            print("  [chatbot] No T&C checkbox to accept — proceeding", flush=True)
            return "no-tc"

        # Checkbox is offscreen (translateY off-viewport) so Playwright actionability
        # times out. Use element.evaluate("el => el.click()") to fire the click in-page
        # without actionability checks — triggers the React change event.
        checkbox_loc = self.page.locator(_checkbox_sel).first
        await checkbox_loc.evaluate("(el) => el.click()")
        print("  [chatbot] Clicked T&C checkbox (in-page)", flush=True)
        await self.page.wait_for_timeout(1_000)
        await self.page.screenshot(path=self._screenshot_path("02b_after_checkbox"))

        # Accept button: filter all buttons in the widget for text containing "accept".
        accept_loc = (
            self.page.locator("#chat-widget-container button")
            .filter(has_text="ccept")  # matches "Accept" / "accept terms" etc.
            .first
        )
        if await accept_loc.count() > 0:
            await accept_loc.evaluate("(el) => el.click()")
            print("  [chatbot] Clicked 'Accept Terms of Service' button (in-page)", flush=True)
            await self.page.wait_for_timeout(1_500)
            return "accepted"

        return "checkbox-clicked-no-accept-button"

    async def ensure_chat_open_after_tc(self) -> None:
        """Handle page navigation after T&C acceptance — reopen chat if needed."""
        for _retry in range(3):
            try:
                await self.page.wait_for_load_state("domcontentloaded", timeout=10_000)
            except Exception:
                pass
            await self.page.wait_for_timeout(5_000)
            await self._dismiss_oauth_consent()

            try:
                await self.page.screenshot(path=self._screenshot_path("03_tc_done"))
                # Check the chat INPUT first, same idiom as _click_open_launcher /
                # _grant_account_access / _start_conversation_if_present. is_visible() only
                # checks CSS visibility, not aria-hidden/pointer-events, so the collapsed
                # launcher (aria-hidden="true", covered by the open panel) still reports
                # visible=true once the chat is already open — clicking it then hangs for the
                # full 30s Playwright actionability timeout on a covered, non-interactive
                # element. Skip the click whenever the input is already there.
                if await self.page.locator(self._INPUT_SEL).first.count() > 0:
                    print(f"  [chatbot] post-T&C check: already-open (attempt {_retry + 1})", flush=True)
                    break
                open_btn = self.page.locator(
                    '#chat-widget-container button[aria-label="Open chat"]'
                ).first
                if await open_btn.count() > 0 and await open_btn.is_visible():
                    await open_btn.click()
                    print(f"  [chatbot] post-T&C check: reopened (attempt {_retry + 1})", flush=True)
                    await self.page.wait_for_timeout(2_000)
                else:
                    print(f"  [chatbot] post-T&C check: already-open (attempt {_retry + 1})", flush=True)
                break
            except Exception as exc:
                if "Execution context was destroyed" in str(exc) or "navigation" in str(exc).lower():
                    print(f"  [chatbot] Page navigated after T&C — retrying ({_retry + 1}/3) …", flush=True)
                    await self.page.wait_for_timeout(3_000)
                    continue
                raise

    async def send_message(self, message: str) -> str:
        """Type and submit a message. Returns 'filled' or error.

        Uses Playwright native locators (pierces closed shadow roots via CDP).
        Polls for the input to appear then uses fill()+press("Enter") which
        properly triggers React's synthetic event system.
        """
        print(f"  [chatbot] Typing: '{message}' …", flush=True)

        _input_sel = (
            '#chat-widget-container input[placeholder*="message" i],'
            '#chat-widget-container input[placeholder*="type" i],'
            '#chat-widget-container textarea,'
            '#chat-widget-container input[type="text"]'
        )

        # Signed-in pre-chat gates before the input renders:
        #   (1) in-widget 'Allow account access?' Accept/Deny consent — no reload, loop-safe.
        #   (2) returning-user 'Welcome back → Start the Conversation' — RELOADS + closes the
        #       widget, so it's handled once (with re-open) OUTSIDE the poll loop.
        #   (3) header 'Enable access' anchor — NAVIGATES the tab and closes the widget.
        #       Settled here, once, with allow_navigation=True so the recovery runs before we
        #       start polling for the input. The in-loop calls below deliberately leave it.
        await self._grant_account_access(allow_navigation=True)
        await self._start_conversation_if_present()
        await self._grant_account_access(allow_navigation=True)  # can follow the post-reload re-open

        input_loc = None
        for _ in range(30):  # ~15s
            loc = self.page.locator(_input_sel).first
            if await loc.count() > 0:
                input_loc = loc
                break
            await self._grant_account_access()  # reload-safe consent can appear a beat late
            await self.page.wait_for_timeout(500)

        if not input_loc:
            print("  [chatbot] fill result: no-input", flush=True)
            # Diagnostic: capture what IS on screen (buttons + a shot) so a new pre-chat
            # gate that blocks the input is visible in the report instead of a bare no-input.
            try:
                await self.page.screenshot(path=self._screenshot_path("04_no_input"))
                btns = await self.page.locator("#chat-widget-container button").all_inner_texts()
                print(f"  [chatbot] no-input debug — widget buttons: {btns!r}", flush=True)
            except Exception:
                pass
            return "no-input"

        result = "no-fill"
        try:
            # fill() properly triggers React's input events; press("Enter") submits.
            await input_loc.fill(message)
            await input_loc.press("Enter")
            result = "filled"
        except Exception as exc:
            # Fallback for offscreen / intercepted inputs: React-native value setter.
            try:
                el = await input_loc.element_handle()
                if el:
                    await el.evaluate("""(el, msg) => {
                        const proto = el.tagName === 'TEXTAREA'
                            ? window.HTMLTextAreaElement.prototype
                            : window.HTMLInputElement.prototype;
                        const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
                        setter.call(el, msg);
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                        el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true }));
                        el.dispatchEvent(new KeyboardEvent('keyup',   { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true }));
                    }""", message)
                    result = "filled"
            except Exception:
                result = f"error: {exc}"

        print(f"  [chatbot] fill result: {result}", flush=True)

        if result == "filled":
            # Also click Send button if the widget uses one instead of Enter.
            send_btn = self.page.locator(
                '#chat-widget-container button[aria-label*="send" i],'
                '#chat-widget-container button[type="submit"]'
            ).first
            if await send_btn.count() > 0:
                try:
                    await send_btn.evaluate("(el) => el.click()")
                except Exception:
                    pass
            print("  [chatbot] message submitted", flush=True)
            await self.page.screenshot(path=self._screenshot_path("05_message_sent"))

        return result

    async def capture_response(self, user_message: str, timeout_s: int = 90, *, raise_on_timeout: bool = True) -> str:
        """Wait for bot response and return the text. Polls for stable text.

        Uses Playwright native locators (pierces closed shadow roots via CDP).
        Polls until the response text stabilises for ~2s, or timeout_s elapses.

        Returns the bot's WHOLE turn: every text node that is new since the question was
        submitted AND positioned after the question's own bubble, joined by newlines. The
        answer is split across several nodes, so a single node is only ever a fragment.
        The per-turn preamble ("Welcome, <name>! Thanks for reaching out.") is included —
        the bot did say it. The standing greeting is excluded on both counts: it predates
        the question and sits above it.

        Raises ChatbotTimeoutError if no stable response arrives within timeout_s, or if
        the question itself never appeared in the transcript (meaning it was never sent),
        when raise_on_timeout is True (default). When raise_on_timeout=False, returns the
        last partial text seen, or "" if the question never appeared.
        """
        print(f"  [chatbot] Waiting for bot response (up to {timeout_s}s) …", flush=True)

        # ol/ul: the bubble is inline-styled (no class), so without them a list in the
        # reply matched nothing and was silently dropped. Measured 2026-10-05 (guest, UAT,
        # "Are there any open cases for me?"): the reply's 5-step list — step 1 "Log in to
        # your Okta Admin Dashboard." — was missing, so the #10 login-prompt judge scored
        # 0.50 on "…by following these steps:" followed by no steps. Whole lists rather
        # than li: a single short item would fall under the len(t) > 20 filter below.
        _msg_sel = (
            '#chat-widget-container [class*="message"],'
            '#chat-widget-container [class*="Message"],'
            '#chat-widget-container [role="log"] > div,'
            '#chat-widget-container p,'
            '#chat-widget-container ol,'
            '#chat-widget-container ul'
        )
        _thinking_sel = (
            '#chat-widget-container [class*="thinking"],'
            '#chat-widget-container [class*="Thinking"],'
            '#chat-widget-container [class*="loading"],'
            '#chat-widget-container [class*="spinner"]'
        )

        # Text already on screen when the question was submitted. The widget's standing
        # greeting ("Hello! I'm the Okta Support Agent …") lives here — it renders on
        # open, before any message is sent.
        #
        # Compared as a SET, not a Counter. The selector union above overlaps (a message
        # container and its own <p> both match) and the widget re-renders when a message
        # is appended, so pre-existing text starts matching extra nodes and its occurrence
        # count rises. A count-based check reads that as "new" and returns the greeting as
        # if it were the reply. Identity is what matters, not how many nodes carry it.
        before_texts = {
            t.strip() for t in await self.page.locator(_msg_sel).all_inner_texts()
            if t.strip()
        }

        last_response = ""
        stable_count = 0
        question_seen = False

        for i in range(timeout_s * 2):  # 500ms polls
            await self.page.wait_for_timeout(500)
            try:
                # The account-access consent can also arrive as the reply to an account
                # question; grant it (throttled ~every 3s) so we wait for the REAL answer
                # rather than capturing the consent card. Its copy is filtered out below.
                if i % 6 == 0:
                    await self._grant_account_access()

                is_thinking = (
                    await self.page.locator(_thinking_sel).count() > 0
                    or await self.page.locator("#chat-widget-container").get_by_text("Thinking", exact=False).count() > 0
                )

                all_texts = [
                    t.strip() for t in await self.page.locator(_msg_sel).all_inner_texts()
                    if t.strip()
                ]

                # The transcript renders chronologically, so our own question's bubble is the
                # boundary: the standing greeting sits above it, the bot's turn below.
                #
                # Measured 2026-08-24 (authenticated, "What is Okta?"):
                #   [0] "Hello! I'm the Okta Support Agent …"          standing greeting
                #   [1] "How can I help you today?"                    standing greeting
                #   [2] "What is Okta?"                            <-- our question
                #   [3] "Welcome, TDIDevProd SATest! Thanks …"         per-turn preamble
                #   [4] "Okta is a cloud-based Identity …"             the answer
                #   [5] "Here are some of the core capabilities …"     the answer, continued
                #
                # JOINED across [3:] rather than picking one node: the answer is split over
                # several nodes, so any single-node pick returns a fragment — and picking the
                # FIRST returned only the preamble, which is how a question whose answer never
                # arrived still satisfied a `len(reply) > 10` assertion. The preamble is kept:
                # the bot did say it, and a judge rubric reads it alongside the real content.
                #
                # If the question isn't in the transcript yet we fall back to "all new text"
                # rather than returning nothing, so a widget that renders the user's own
                # message differently still works. Never seeing it at all is caught after the
                # loop — that means the message was never sent.
                # LAST occurrence, not the first: in a multi-turn session the same question
                # can be asked twice, and the boundary must be the CURRENT turn — anchoring
                # to an older bubble would put prior turns below the boundary.
                #
                # No test repeats a question today, and the `not in before_texts` filter
                # below independently drops prior-turn text, so this is hardening rather
                # than a live bug fix. It matters because it keeps the two filters
                # independent: a prior-turn node whose text CHANGED after the baseline
                # (still streaming, or altered by a re-render) reads as "new" and would
                # otherwise satisfy both an early boundary and the freshness check.
                q_index = None
                for idx in range(len(all_texts) - 1, -1, -1):
                    if all_texts[idx] == user_message:
                        q_index = idx
                        question_seen = True
                        break

                candidates = [
                    t for idx, t in enumerate(all_texts)
                    if (q_index is None or idx > q_index)
                    and t not in before_texts
                    and len(t) > 20
                    and t != user_message
                    and "account access" not in t.lower()  # ignore the consent modal copy
                ]
                bot_response = "\n".join(candidates)

                if bot_response and not is_thinking:
                    if bot_response == last_response:
                        stable_count += 1
                        # ~10s stable, not 2s. Measured 2026-08-24 (authenticated,
                        # "What is Okta?"): the agent streams in bursts with a ~4s lull
                        # between paragraph groups, and the thinking indicator reads False
                        # during that lull, so a short window mistakes a lull for the end.
                        #
                        #    2s  window → 421 chars /  3 nodes, returned at 23.6s
                        #    6s  window → 569 chars /  5 nodes, returned at 31.0s
                        #   reference full answer (separate run) → 713 chars / 6 nodes,
                        #   still streaming until 29.2s
                        #
                        # Answer length varies per run, so 569 could not be shown to be
                        # complete; widened to 10s for margin over the observed lull. The
                        # cost is bounded — up to ~8s per capture_response call — and a
                        # truncated reply is far more expensive than a slow test.
                        if stable_count >= 20:
                            # Report what was captured. Callers print truncated replies
                            # (reply[:200]) and the HTML report omits the text entirely, so
                            # without this a silently truncated reply is invisible — a
                            # 3-node/421-char capture of a 6-node/713-char answer read as a
                            # pass for four consecutive runs.
                            print(
                                f"  [chatbot] reply captured: {len(bot_response)} chars across "
                                f"{len(candidates)} node(s) after {i * 0.5:.1f}s",
                                flush=True,
                            )
                            await self.page.screenshot(path=self._screenshot_path("06_bot_response"))
                            return bot_response
                    else:
                        stable_count = 0
                        last_response = bot_response
            except Exception:
                pass

        await self.page.screenshot(path=self._screenshot_path("06_bot_response"))

        # Invariant: if our own question never rendered in the transcript, it was never sent
        # (the header 'Enable access' anchor used to navigate the tab mid-send and leave
        # send_message returning 'no-input'). Surrounding widget text is NOT a reply, and
        # returning it is what let a never-asked question report as a pass.
        if not question_seen:
            detail = (
                f"{user_message!r} never appeared in the transcript within {timeout_s}s — the "
                f"message was almost certainly never sent (check send_message's return value). "
                f"Refusing to report surrounding widget text as a reply; last seen: {last_response!r}"
            )
            print(f"  [chatbot] {detail}", flush=True)
            if raise_on_timeout:
                raise ChatbotTimeoutError(detail)
            return ""

        if raise_on_timeout:
            raise ChatbotTimeoutError(
                f"No stable bot response within {timeout_s}s — last seen: {last_response!r}"
            )
        return last_response

    async def widget_text(self) -> str:
        """Return all text currently inside the widget shadow root (best-effort)."""
        try:
            texts = await self.page.locator(
                '#chat-widget-container [class*="message"],'
                '#chat-widget-container [class*="Message"],'
                '#chat-widget-container p'
            ).all_inner_texts()
            return " ".join(t for t in texts if t)
        except Exception:
            return ""

    async def send_and_wait(self, message: str, timeout_s: int = 90) -> str:
        """Send a message and BLOCK until the reply has arrived and stabilised.

        Multi-turn-safe and slow-response-safe: the widget disables the input
        while the agent is generating, so firing the next message too early gets
        it dropped. This waits for the widget's total text to grow past its
        pre-send size and then stop changing before returning. Returns the final
        widget text (lowercased callers can scan it).
        """
        before = len(await self.widget_text())
        await self.send_message(message)
        last_len, stable = -1, 0
        for _ in range(timeout_s * 2):  # 500ms polls
            await self.page.wait_for_timeout(500)
            text = await self.widget_text()
            if len(text) > before + 10:  # new content has appeared
                if len(text) == last_len:
                    stable += 1
                    if stable >= 6:  # ~3s unchanged → reply complete
                        return text
                else:
                    stable, last_len = 0, len(text)
        return await self.widget_text()

    async def open_menu(self) -> str:
        """Click the three-dots 'Open menu' control. Returns 'opened' or an error string."""
        try:
            menu_loc = self.page.locator(
                '#chat-widget-container [aria-label="Open menu"]'
            ).first
            if await menu_loc.count() > 0:
                await menu_loc.evaluate("(el) => el.click()")
                await self.page.wait_for_timeout(800)
                print("  [chatbot] open_menu: opened", flush=True)
                return "opened"
        except Exception:
            pass
        print("  [chatbot] open_menu: no-menu", flush=True)
        return "no-menu"

    async def reset_chat(self) -> str:
        """Open the widget menu and click 'Reset chat'. Returns 'reset', or an error string.

        Behaviour measured 2026-08-26 (guest, dev): the click acts immediately — there is no
        confirmation prompt — and the transcript drops back to the standing greeting with the
        widget still open and the input usable.

        Tests depend on this (test_02 asserts #5 on it; test_16 resets between failure cases;
        test_15 needs the clean state before capturing), so failures screenshot themselves
        rather than returning a bare string.
        """
        before = len(await self._message_texts())

        menu = await self.open_menu()
        if menu != "opened":
            print(f"  [chatbot] reset_chat: menu would not open ({menu})", flush=True)
            await self._shot_quietly("04_reset_failed")
            return f"no-menu ({menu})"

        if not await self._click_by_text("Reset chat"):
            print("  [chatbot] reset_chat: no 'Reset chat' item in the menu", flush=True)
            await self._shot_quietly("04_reset_failed")
            return "no-reset-item"

        # Poll for the transcript to actually shrink rather than sleeping a fixed 2.5s. A fixed
        # settle was the same class of non-determinism test_15 was fixed to remove: under CI
        # load a slow re-render meant the caller captured a half-reset widget.
        for _ in range(20):  # ~10s
            await self.page.wait_for_timeout(500)
            if len(await self._message_texts()) < before:
                print(f"  [chatbot] reset_chat: cleared ({before} → "
                      f"{len(await self._message_texts())} nodes)", flush=True)
                return "reset"

        # Nothing shrank. Either there was nothing to clear (already just the greeting) or the
        # reset silently did not take — the caller cannot tell those apart, so say which.
        after = len(await self._message_texts())
        if before <= 2:
            print(f"  [chatbot] reset_chat: clicked; transcript was already minimal "
                  f"({before} nodes)", flush=True)
            return "reset"
        print(f"  [chatbot] reset_chat: clicked but the transcript did not shrink "
              f"({before} → {after} nodes)", flush=True)
        await self._shot_quietly("04_reset_failed")
        return "reset-no-effect"

    async def _message_texts(self) -> list[str]:
        """Non-empty message-node texts currently in the widget (same selector as capture)."""
        try:
            return [
                t.strip() for t in await self.page.locator(
                    '#chat-widget-container [class*="message"],'
                    '#chat-widget-container [class*="Message"],'
                    '#chat-widget-container [role="log"] > div,'
                    '#chat-widget-container p'
                ).all_inner_texts()
                if t.strip()
            ]
        except Exception:
            return []

    async def _shot_quietly(self, name: str) -> None:
        """Screenshot for a failure artefact; never let the capture itself raise."""
        try:
            await self.page.screenshot(path=self._screenshot_path(name))
        except Exception as exc:
            print(f"  [chatbot] could not save {name} screenshot: {type(exc).__name__}", flush=True)

    async def _click_by_text(self, target: str) -> bool:
        """Click the element whose text equals `target` inside the chat widget."""
        try:
            loc = self.page.locator("#chat-widget-container").get_by_text(
                target, exact=True
            ).first
            if await loc.count() > 0:
                await loc.click(timeout=5_000)
                return True
        except Exception:
            pass
        return False

    # ── Login-from-widget (sheet #6 / "login from chat window") ──────────────
    # The agent renders its login prompt with a clickable <a href="/help/s/login">
    # inside its reply. Previously (dev, 2026-06-04) this prompt was text-only with no
    # CTA; UAT now exposes the real link. Matched by href so a label change ("Login" vs
    # "Log in") can't break it. Same #chat-widget-container pattern the other selectors
    # use (Playwright pierces the closed shadow root via CDP).
    _LOGIN_LINK_SEL = '#chat-widget-container a[href*="/login" i]'

    def login_link(self):
        """Return the locator for the in-widget 'Login' link (caller checks .count())."""
        return self.page.locator(self._LOGIN_LINK_SEL).first

    async def login_link_href(self) -> str | None:
        """Return the href of the in-widget Login link, or None if it isn't present."""
        link = self.login_link()
        if await link.count() == 0:
            return None
        return await link.get_attribute("href")

    async def click_login(self) -> str:
        """Click the in-widget Login link and wait for the community login page.

        Returns:
          - 'navigated' when the URL reaches the /login page
          - 'no-link' when the widget isn't showing a Login link
          - 'not-navigated' when the click does not reach /login within the timeout

        Does NOT complete SSO — the caller drives the Okta login (via the
        'Continue with Okta Workforce Identity' entry).
        """
        link = self.login_link()
        if await link.count() == 0:
            print("  [chatbot] no in-widget Login link present", flush=True)
            return "no-link"
        href = await link.get_attribute("href")
        print(f"  [chatbot] clicking in-widget Login link → {href}", flush=True)
        await link.click()
        try:
            await self.page.wait_for_url("**/login**", timeout=20_000)
        except Exception as exc:
            print(f"  [chatbot] Login click did not reach /login within timeout: {exc}", flush=True)
            print(f"  [chatbot] after Login click → {self.page.url}", flush=True)
            return "not-navigated"
        print(f"  [chatbot] after Login click → {self.page.url}", flush=True)
        return "navigated"

    async def download_transcript(self):
        """Open the menu and click 'Download chat transcript'.

        Returns the local path to the downloaded file, or None if it didn't trigger.
        """
        await self.open_menu()
        try:
            # 15s was tight for a network-backed download on a shared CI runner — widened to
            # 30s (2026-09-04). NOTE: also reproduced with 30s, and the underlying cause is NOT
            # timing — live debugging that day (menu-item markup dump, page-count check across
            # the click) showed the click produces no observable effect at all: no download
            # event, no new page/tab, no navigation on the current page. 'Reset chat' — the
            # adjacent menu item, same open_menu()/_click_by_text() mechanism — works reliably
            # every run. Recorded here so the next person doesn't re-diagnose "is it slow CI"
            # from scratch; the real question is whether this menu item's handler is reliably
            # wired up in this deployment at all.
            async with self.page.expect_download(timeout=30_000) as dl_info:
                if not await self._click_by_text("Download chat transcript"):
                    print("  [chatbot] 'Download chat transcript' menu item not found", flush=True)
                    return None
            download = await dl_info.value
            path = await download.path()
            print(f"  [chatbot] transcript downloaded → {download.suggested_filename}", flush=True)
            return str(path) if path else None
        except Exception as exc:
            print(f"  [chatbot] download_transcript error: {exc}", flush=True)
            return None
        
    async def stop_chat(self) -> bool:
        """Wait for ~2s, then click the stop button and check whether a 'stopped' message appears.

        Clicked through the DOM (el.click()), like the Send button and the menu above, NOT with
        a pointer click. Measured 2026-09-28: CI runners are in us-west-2, where OneTrust shows
        a cookie banner across the bottom of the page (y≈970-1080, 'Cookie Settings' + close X,
        no accept button). When that banner renders AFTER the widget has laid out, the widget's
        input row — and this button — sit underneath it (button at y≈1013). The old
        click(force=True) dispatched a mouse click at the button's coordinates, which landed on
        the banner: the reply was never stopped and test_14 failed with "stop message did not
        appear". Reproduced locally by faking an Oregon geolocation; elementFromPoint at the
        button's centre returned the banner. When the banner is already present first, the
        widget lays out above it (button at y≈903), which is why the failure was intermittent.
        """
        await self.page.wait_for_timeout(2_000)

        # The <button> itself, not the svg <path> inside it: SVG elements have no .click().
        stop_btn = self.page.locator(
            '#chat-widget-container button:has(svg path[d*="M17.25 5"])'
        ).first

        if await stop_btn.count() == 0:
            print("  [chatbot] stop button not found", flush=True)
            return False

        try:
            await stop_btn.evaluate("(el) => el.click()")
        except Exception as exc:
            print(f"  [chatbot] stop button click failed: {type(exc).__name__}: {exc}", flush=True)
            return False
        print("  [chatbot] chat stopped", flush=True)

        await self.page.wait_for_timeout(1_000)

        stop_msg = self.page.locator('#chat-widget-container').get_by_text('stopped this response')
        return await stop_msg.count() > 0
