"""
Workday Test Helper - Direct Workday Integration Testing

This helper tests direct Workday tool integrations:
- Fetching data from Workday (GET operations)
- Updating data in Workday (POST/PUT operations)

Focus is on Workday tool invocation and data validation,
NOT on ServiceNow ticket creation.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from playwright.async_api import Page

from bot_tests.okta_one.conversation_answering import (
    UnansweredQuestionError,
    analyze_with_claude,
    answer_bot_question,
    reasoning_flags_error,
)
from bot_tests.okta_one.utils.dynamic_form import fill_dynamic_form
from bot_tests.okta_one.utils.response_capture import (
    capture_main_content_text,
    extract_new_content,
    looks_like_placeholder,
    looks_truncated,
    wait_for_loading_cycle as _shared_wait_for_loading_cycle,
)
from bot_tests.okta_one.self_healing import LocatorResolutionError, resolve_locator

logger = logging.getLogger(__name__)

# Global PTO request parameters for automated responses
GLOBAL_PTO_CONFIG = {
    "start_date": (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"),  # 7 days from now
    "end_date": (datetime.now() + timedelta(days=9)).strftime("%Y-%m-%d"),    # 9 days from now (3 day time off)
    "duration": "3 days",
    "reason": "Personal time off",
    "time_off_type": "Global VTO (Hours)",  # Use actual Workday time off type
    "time_off_type_alt": "USA Paid Sick Time",  # Alternative time off type
    "hours": "24",
    "cancel_id": "latest",  # For cancel operations
    "address": "123 Main Street, San Francisco, CA 94105",
    "preferred_name": "Test User",
    "last_name": "User",  # matches preferred_name above — asked for separately by some forms
    "business_title": "Senior Software Engineer"
}

async def test_workday_operation(
    page: Page,
    prompt: str,
    test_id: str,
    expected_keywords: List[str],
    expected_tool: str,
    screenshot_dir: Path,
    max_wait_time: int = 90,
    smart_retry: bool = True,
    max_retries: int = 2,
    test_category: str = None,
    healed_selectors: Optional[List[Dict]] = None,
) -> Dict:
    """
    Test Workday tool operation (fetch or update).

    Focus:
    - Direct Workday tool invocation
    - Data retrieval or update success
    - No ServiceNow ticket creation

    Args:
        page: Playwright page object
        prompt: User's prompt to send to bot
        test_id: Unique test identifier
        expected_keywords: Keywords expected in successful response
        expected_tool: Expected Workday tool name
        screenshot_dir: Directory to save screenshots
        max_wait_time: Maximum wait time in seconds

    Returns:
        Dict with:
            - success: bool - Operation succeeded
            - tool_called: str - Workday tool that was invoked
            - data_retrieved: bool - Data was fetched/updated
            - response: str - Bot's response
            - keywords_found: List - Matched keywords
            - thread_url: str - Conversation thread URL
    """
    logger.info("=" * 80)
    logger.info(f"TEST (Workday): {test_id}")
    logger.info("=" * 80)

    screenshot_dir.mkdir(parents=True, exist_ok=True)

    # Helper to take screenshots
    async def capture_screenshot(step_name: str) -> Path:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        filename = f"{test_id}_{step_name}_{timestamp}.png"
        filepath = screenshot_dir / filename
        await page.screenshot(path=str(filepath), full_page=True)
        logger.info(f"📸 Screenshot: {filename}")
        return filepath

    # Helper to wait for the loading indicator to appear then disappear
    async def wait_for_loading_cycle(hidden_timeout_ms: int = 90_000, not_found_wait_ms: int = 30_000) -> None:
        await _shared_wait_for_loading_cycle(
            page,
            screenshot_dir=screenshot_dir,
            healed_selectors=healed_selectors,
            hidden_timeout_ms=hidden_timeout_ms,
            not_found_wait_ms=not_found_wait_ms,
        )

    # Helper to send message
    async def send_message(message: str) -> bool:
        try:
            input_field = await resolve_locator(
                page,
                key="chat.input_textarea",
                candidates=[
                    'textarea[placeholder*="Ask"]',
                    'textarea[placeholder*="message"]',
                    'input[type="text"]',
                    'textarea',
                ],
                description="the chat message input textarea",
                screenshot_dir=screenshot_dir,
                healed_selectors=healed_selectors,
                timeout_ms=5000,
            )
            # The bot can still be mid-processing even though the last text
            # it showed already looked final — the input stays disabled
            # until it's actually ready, which fill()'s default 30s action
            # timeout doesn't always cover (observed skill handoffs taking
            # 100s+). This only costs time when the field is actually still
            # disabled — fill() returns as soon as it becomes enabled, not
            # after a fixed delay — so a generous ceiling here is free in
            # the common case.
            await input_field.fill(message, timeout=150_000)
            await input_field.press('Enter')
            logger.info(f"💬 Sent: {message[:100]}...")
            return True
        except LocatorResolutionError:
            logger.error("✗ Could not find chat input field")
            return False
        except Exception as e:
            logger.error(f"✗ Failed to send message: {e}")
            return False

    # Helper to have a complete conversation with the bot (handles multi-turn)
    async def have_conversation(initial_prompt: str, max_turns: int = 8) -> Optional[str]:
        """Have a complete conversation with the bot, handling all follow-ups."""
        logger.info(f"💬 Starting conversation: {initial_prompt[:100]}...")

        all_responses = []
        current_prompt = initial_prompt

        # Take initial screenshot
        await capture_screenshot("00_conversation_start")

        for turn in range(max_turns):
            logger.info(f"🔄 Conversation turn {turn + 1}/{max_turns}")

            # Baseline BEFORE sending — the response capture below diffs against
            # this full-page snapshot rather than relying on any one CSS/XPath
            # selector for "a chat message" (bulleted lists, numbered lists, and
            # plain paragraphs all render with different markup, and selectors
            # tuned for one of those silently miss the others). This also keeps
            # every prior turn's text from leaking into later turns' captures.
            baseline_body = await capture_main_content_text(page)

            # Send message
            if not await send_message(current_prompt):
                logger.error(f"❌ Failed to send message on turn {turn + 1}")
                break

            # Wait for bot response
            bot_response = await get_bot_response_raw(user_prompt=current_prompt, baseline_body=baseline_body)

            if not bot_response:
                logger.warning(f"⚠️ No response on turn {turn + 1}")
                break

            logger.info(f"📩 Bot said: {bot_response[:200]}...")

            # Bot repeating itself means it's stuck, not that it needs another answer
            if all_responses and bot_response == all_responses[-1]:
                logger.warning("⚠️ Bot sent a duplicate response — stuck, ending conversation")
                break

            all_responses.append(bot_response)

            # Take screenshot after each response
            await capture_screenshot(f"turn_{turn + 1}_response")

            context = {"prompt": initial_prompt, **GLOBAL_PTO_CONFIG}
            analysis = await analyze_with_claude(bot_response, context)

            # Prefer Claude's classification of whether the bot is actually asking
            # something (informational replies often contain a stray "?" in a
            # closing "anything else?" without needing any further input from us);
            # fall back to the naive check only if Claude is unavailable.
            if analysis is not None:
                needs_response = bool(analysis.get("is_question") or analysis.get("is_approval_request"))
            else:
                needs_response = "?" in bot_response

            if not needs_response:
                # This is the final "action performed" confirmation as often as
                # it's genuinely informational — verify it before accepting it
                # as success. answer_bot_question() never even runs here (there's
                # nothing to answer), so this is the only place that would ever
                # catch a completion message that itself admits something's off
                # (e.g. "your name has been updated to Alex OOO-AI").
                if analysis and reasoning_flags_error(analysis):
                    raise UnansweredQuestionError(bot_response, context)
                logger.info("✓ Bot is not asking questions, conversation complete")
                break

            # Answer it — raises UnansweredQuestionError if neither Claude nor
            # heuristics can produce a context-grounded answer, which the caller
            # surfaces as a distinct, diagnosable failure reason.
            next_response = await answer_bot_question(bot_response, context, analysis=analysis)
            logger.info(f"✓ Answering follow-up → '{next_response[:100]}'")

            # Continue conversation with the response
            current_prompt = next_response

        # Return all bot responses combined
        full_conversation = "\n".join(all_responses)
        logger.info(f"✓ Conversation complete with {len(all_responses)} exchanges")

        # Take final screenshot
        await capture_screenshot("99_conversation_complete")

        return full_conversation

    # Helper to get bot response via API interception
    async def get_bot_response_raw(timeout_ms: int = 90000, user_prompt: str = "", baseline_body: str = "") -> Optional[str]:
        """Wait for bot response by diffing full-page text against baseline_body.

        Deliberately not selector-based: this bot renders replies as plain
        paragraphs, bulleted lists, or numbered lists depending on content, and
        a selector tuned for one of those silently misses the others (which is
        exactly what caused answers based on truncated text, e.g. "I need two
        details to update your preferred name:" with the actual bullet points
        never captured). Diffing the whole page's text is immune to markup
        shape — see extract_new_content()/clean_bot_text() below.
        """
        logger.info("⏳ Waiting for bot response via API...")

        response_data = {"complete": False, "response": None, "tools_called": []}
        sent_messages = [user_prompt]  # everything WE'VE sent this turn, filtered out of the diff

        async def capture_new_text() -> str:
            current_body = await capture_main_content_text(page)
            new_text = clean_bot_text(extract_new_content(baseline_body, current_body) or "")
            sent_clean = {m.strip().lower() for m in sent_messages if m}
            lines = [line for line in new_text.split('\n') if line.strip().lower() not in sent_clean]
            return '\n'.join(lines).strip()

        async def handle_response(response):
            """Intercept API responses to capture bot's reply."""
            try:
                # Look for LangGraph API endpoints
                if "/api/langgraph/threads" in response.url or "/runs/stream" in response.url:
                    if response.status == 200:
                        try:
                            data = await response.json()
                            logger.info(f"📡 Intercepted response from: {response.url}")
                            logger.info(f"📦 Response data keys: {list(data.keys()) if isinstance(data, dict) else type(data)}")

                            # Store the response data
                            response_data["complete"] = True
                            response_data["raw_data"] = data

                            # Try to extract message content
                            if isinstance(data, dict):
                                # Common patterns for message content
                                for key in ["message", "content", "text", "response", "data"]:
                                    if key in data:
                                        response_data["response"] = str(data[key])
                                        logger.info(f"✓ Found response in key '{key}'")
                                        break

                                # Look for tool calls
                                if "tools" in data or "tool_calls" in data or "actions" in data:
                                    response_data["tools_called"] = data.get("tools") or data.get("tool_calls") or data.get("actions")
                                    logger.info(f"🔧 Tools called: {response_data['tools_called']}")
                        except Exception as e:
                            logger.warning(f"Could not parse JSON response: {e}")
            except Exception as e:
                logger.debug(f"Response handler error: {e}")

        # Set up response listener
        page.on("response", handle_response)

        try:
            # First wait a bit for message to send
            await page.wait_for_timeout(2000)

            # Wait for loading element to appear (bot started), then disappear
            logger.info("⏳ Waiting for loading element to appear...")
            await wait_for_loading_cycle()

            # Wait 2 more seconds after loading disappears
            logger.info("⏳ Waiting 2 more seconds for response to stabilize...")
            await page.wait_for_timeout(2000)

            # Some requests get a structured "a few more details" form instead
            # of (or in addition to) a free-text follow-up — check for one and
            # fill it before falling back to text-based Q&A, which can't see
            # or interact with actual form inputs at all.
            context = {"prompt": user_prompt, **GLOBAL_PTO_CONFIG}
            if await fill_dynamic_form(page, context, screenshot_dir, healed_selectors):
                await page.wait_for_timeout(3000)
                await wait_for_loading_cycle(hidden_timeout_ms=30_000)
                logger.info("✓ Form submission processed")
                await page.wait_for_timeout(2000)

            # Check if bot is asking follow-up questions (for multi-turn interactions)
            # Only respond if there's a clear question being asked
            logger.info("🔍 Checking if bot is asking follow-up questions...")

            new_text = await capture_new_text()
            latest_messages = [line.strip().lower() for line in new_text.split('\n') if "?" in line][-3:]

            # Only respond if bot explicitly asks a question. If we can't answer it
            # here, leave it for have_conversation()'s own answering pass on the
            # returned text rather than failing the whole turn from inside this
            # "wait for response" helper.
            for bot_question in latest_messages:
                try:
                    answer = await answer_bot_question(bot_question, context)
                except UnansweredQuestionError:
                    logger.warning(f"⚠️ Bot asked a question but I don't know how to answer yet: {bot_question[:100]}")
                    continue

                logger.info(f"✅ Answering follow-up → {answer}")
                sent_messages.append(answer)
                response_sent = await send_message(answer)

                # If we responded, wait for bot to process
                if response_sent:
                    logger.info("✓ Sent automated response, waiting for bot...")
                    await page.wait_for_timeout(3000)
                    await wait_for_loading_cycle(hidden_timeout_ms=30_000)
                    logger.info("✓ Follow-up response processed")
                    await page.wait_for_timeout(2000)
                    break  # Only answer one question at a time

            # Check for approve/confirm button (for POST operations like creating tickets)
            logger.info("🔍 Checking for approval buttons...")
            try:
                approve_button = await resolve_locator(
                    page,
                    key="workday.approve_button",
                    candidates=[
                        'button:has-text("Approve")',
                        'button:has-text("Confirm")',
                        'button:has-text("Submit")',
                        'button:has-text("Yes")',
                        '[role="button"]:has-text("Approve")',
                        '[role="button"]:has-text("Confirm")',
                    ],
                    description="the Approve/Confirm button the bot shows to authorize an action",
                    screenshot_dir=screenshot_dir,
                    healed_selectors=healed_selectors,
                    timeout_ms=300,
                    heal=False,  # most turns have no approve button at all — that's normal, not a UI break
                )
                logger.info("✓ Found approval button")

                # Verify the confirmation summary shown alongside the button
                # before clicking it — answer_bot_question() already refuses
                # to hand back an answer for anything whose own reasoning
                # flags a discrepancy (wrong name, wrong date, a field
                # silently dropped) instead of approving it anyway; reuse
                # that here rather than clicking Approve unconditionally.
                # The button can render before the summary text next to it
                # finishes streaming in, so give a "Thinking"-only capture a
                # moment rather than judging the button against empty content.
                confirmation_text = ""
                for _ in range(3):
                    confirmation_text = await capture_new_text()
                    if confirmation_text and not looks_like_placeholder(confirmation_text):
                        break
                    await page.wait_for_timeout(2000)

                if confirmation_text and not looks_like_placeholder(confirmation_text):
                    await answer_bot_question(confirmation_text, context)  # raises if flagged

                await approve_button.click()
                logger.info("✓ Verified confirmation summary and clicked approval button")

                # Wait for action to complete
                await page.wait_for_timeout(3000)
                await wait_for_loading_cycle(hidden_timeout_ms=30_000)
                logger.info("✓ Approval action completed (loading finished)")
                await page.wait_for_timeout(2000)
            except LocatorResolutionError:
                pass

            # Final capture — retry with a short grace window if the diffed text
            # is empty or looks mid-stream (e.g. "I need two details to update
            # your preferred name:" with the actual bullet points not rendered
            # yet). Answering off a truncated intro line instead of the real
            # list/question is what caused visibly wrong answers before.
            final_content = None
            new_text = ""
            for attempt in range(3):
                new_text = await capture_new_text()
                if new_text and not looks_truncated(new_text):
                    break
                logger.warning(
                    f"⚠️ Bot message missing or looks mid-stream (attempt {attempt + 1}/3): {new_text[:80]!r} — giving it a moment"
                )
                await page.wait_for_timeout(3000)

            if new_text:
                final_content = new_text
                logger.info(f"✓ Bot response captured ({len(final_content)} chars)")
            else:
                logger.warning("⚠️ No bot message found after retrying")

            # Also log API response data if captured
            if response_data.get("complete"):
                logger.info(f"✓ API response also captured via interception")
                if response_data.get("tools_called"):
                    logger.info(f"🔧 Tools from API: {response_data['tools_called']}")

            return final_content

        except UnansweredQuestionError:
            # A dynamic form appeared with a field we can't ground an answer
            # for — surface this distinctly rather than letting the broad
            # except below swallow it into a generic body-text fallback.
            raise
        except Exception as e:
            logger.error(f"Error capturing response: {e}")
            # Fallback to body text
            try:
                return await page.inner_text('body')
            except:
                return None
        finally:
            # Remove response listener
            try:
                page.remove_listener("response", handle_response)
            except:
                pass

    def clean_bot_text(text: str) -> str:
        """Remove sidebar/chrome noise from extracted text (same UI shell as
        the ServiceNow suite — see servicenow_smart_ai_helper.py's version).
        """
        if not text:
            return ""
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if 'Generative AI may display inaccurate' in stripped:
                continue
            if 'Ask me about' in stripped:
                continue
            if stripped in ('New Chat', 'Connect Tools', 'RECENT', 'Log out', 'alpha', 'My Tickets', 'BETA', 'Okta One', 'Thinking'):
                continue
            if stripped.startswith('New conversation'):
                continue
            if re.match(r'^Connect Tools \(\d+/\d+\)', stripped):
                continue
            cleaned_lines.append(stripped)
        return '\n'.join(cleaned_lines).strip()

    def detect_workday_tool_usage(response: str, expected_tool: str) -> Dict:
        """Detect if Workday tool was used based on response content."""
        response_lower = response.lower()

        # First check for access/permission errors (CRITICAL).
        # Deliberately narrow — a generic "I'm not able to ..." also covers
        # legitimate business outcomes (e.g. "I'm not able to find a matching
        # request to cancel"), which is a not-found result, not an access issue.
        access_denied_patterns = [
            "don't have access", "do not have access", "don't have access to your profile",
            "unable to access", "cannot access", "no access", "not authorized",
            "i'm not able to access", "i am not able to access",
            "not able to provide access", "don't have permission", "do not have permission",
        ]

        for pattern in access_denied_patterns:
            if pattern in response_lower:
                logger.error(f"❌ Bot reported access denied: '{pattern}' found in response")
                return {
                    "tool_called": False,
                    "tool_name": None,
                    "confidence": 0,
                    "error": f"Access denied: Bot said '{pattern}'",
                    "is_servicenow_fallback": False,
                    "is_access_denied": True
                }

        # Tool-specific detection patterns
        tool_patterns = {
            "get_pay_statements": [
                "pay statement", "payslip", "gross pay", "net pay", "deductions",
                "salary", "compensation", "pay period", "earnings"
            ],
            "get_leave_balance": [
                "pto balance", "leave balance", "vacation days", "sick leave",
                "available hours", "accrued", "time off balance",
                "vto balance", "global vto", "hours available", "balance is"
            ],
            "enter_time_off": [
                "time off requested", "leave requested", "pto requested",
                "vacation requested", "request submitted", "time off created",
                "request has been submitted", "time-off request has been submitted",
                "vto request", "time off has been requested", "successfully submitted"
            ],
            "adjust_time_off": [
                "time off cancelled", "request cancelled", "time off modified",
                "request updated", "cancelled successfully", "request has been cancelled",
                "request has been updated", "has been changed", "has been modified",
                "unable to find a matching", "no matching request", "couldn't find a request",
                "could not find a request", "no pending request"
            ],
            "get_expense_status": [
                "expense status", "expense report", "reimbursement",
                "approved", "pending", "submitted"
            ],
            "get_employment_verification_letter": [
                "employment letter", "verification letter", "letter generated",
                "proof of employment"
            ],
            "change_business_title": [
                "title updated", "title changed", "job title", "position updated"
            ],
            "change_preferred_name": [
                "name updated", "preferred name", "name changed"
            ],
            "change_home_address": [
                "address updated", "home address", "address changed"
            ],
            "get_direct_reports": [
                "direct report", "direct reports", "reports to you",
                "team member", "reporting to you", "your team"
            ]
        }

        # Check for expected tool patterns FIRST (positive detection)
        # This should be done BEFORE checking for ServiceNow mentions
        if expected_tool in tool_patterns:
            patterns = tool_patterns[expected_tool]
            matches = sum(1 for pattern in patterns if pattern in response_lower)

            if matches > 0:
                confidence = min(100, matches * 25)
                logger.info(f"✓ Workday tool detected: {expected_tool} (confidence: {confidence}%)")
                return {
                    "tool_called": True,
                    "tool_name": expected_tool,
                    "confidence": confidence,
                    "is_servicenow_fallback": False
                }

        # Only check for ServiceNow fallback if Workday tool was NOT detected
        # ServiceNow is only a problem if bot DIDN'T provide Workday data
        ticket_indicators = [
            "servicenow", "ticket created", "case created", "ritm", "inc",
            "create a ticket", "submit a ticket"
        ]

        # Exclude soft suggestions like "I can help you raise an HR case"
        strong_ticket_indicators = any(indicator in response_lower for indicator in ticket_indicators)

        if strong_ticket_indicators:
            logger.warning("⚠️ Bot created ServiceNow ticket instead of using Workday tool")
            return {
                "tool_called": False,
                "tool_name": None,
                "confidence": 0,
                "error": "Bot routed to ServiceNow instead of Workday",
                "is_servicenow_fallback": True
            }

        return {
            "tool_called": False,
            "tool_name": None,
            "confidence": 0,
            "error": f"Tool {expected_tool} was not invoked",
            "is_servicenow_fallback": False
        }

    def check_data_operation(response: str, expected_tool: str) -> Dict:
        """Check if data was successfully fetched or updated."""
        response_lower = response.lower()

        # Read operations (data fetch)
        read_operations = ["get_pay_statements", "get_leave_balance", "get_expense_status", "get_direct_reports"]

        # Write operations (data update)
        write_operations = [
            "enter_time_off", "adjust_time_off", "change_business_title",
            "change_preferred_name", "change_home_address"
        ]

        # CRITICAL: Check for failure/error indicators FIRST (these override everything)
        critical_error_indicators = [
            "don't have access", "do not have access", "not able to", "not able to pull",
            "unable to retrieve", "unable to fetch", "unable to pull", "unable to access",
            "cannot access", "cannot retrieve", "cannot fetch", "cannot pull",
            "not available", "error", "failed to fetch", "failed to retrieve",
            "no data", "no access", "access denied", "permission denied",
            "i'm not able", "i am not able", "i don't have", "i do not have"
        ]

        for error in critical_error_indicators:
            if error in response_lower:
                logger.error(f"❌ CRITICAL: Data operation failed - '{error}' found in response")
                return {
                    "data_retrieved": False,
                    "operation_type": "failed",
                    "has_error": True,
                    "error_reason": error
                }

        if expected_tool in read_operations:
            # For read operations, we need ACTUAL data, not just keywords
            # Check for specific data patterns (numbers, amounts, specific values)

            # Real data indicators - must have concrete values OR Workday-specific responses
            has_numeric_data = bool(re.search(r'\d+\s*(hours?|days?|dollars?|\$|report)', response_lower))
            has_amount = bool(re.search(r'\$\d+', response))
            has_concrete_date = bool(re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', response))
            has_status_value = any(word in response_lower for word in [
                "approved", "pending", "submitted", "completed", "in progress",
                "waiting for approval", "being reviewed", "no expense reports found",
                "no reports found", "no expense reports", "there are no",
                "expense operations team", "manager"
            ])

            # Workday-specific business logic responses (prove tool was called even if action blocked)
            has_workday_constraint = any(phrase in response_lower for phrase in [
                "pending name change request", "pending request", "already exists in workday",
                "workday account", "workday system", "workday policy", "accrual rate",
                "unlimited pto plan", "tracked balance", "enrolled plans", "time off policy"
            ])

            # A direct-reports listing rarely contains a number/amount/date/status
            # word at all — it's just names/titles — so it needs its own signal
            # rather than relying on one of the generic checks above to
            # incidentally match.
            has_direct_reports_data = any(phrase in response_lower for phrase in [
                "direct report", "reports to you", "no direct reports",
                "you don't have any direct reports", "you do not have any direct reports"
            ])

            # Real data means at least one of these
            has_real_data = (
                has_numeric_data or has_amount or has_concrete_date
                or has_status_value or has_workday_constraint or has_direct_reports_data
            )

            return {
                "data_retrieved": has_real_data,
                "operation_type": "read",
                "has_error": False
            }

        elif expected_tool in write_operations:
            # For write operations, check for explicit success

            # FIRST: Check for blocking conflicts that prevent the operation
            blocking_conflicts = [
                "validation error", "conflicting with your request",
                "pending or in-progress", "in-progress home address change",
                "cannot be processed", "cannot process"
            ]

            has_blocking_conflict = any(conflict in response_lower for conflict in blocking_conflicts)
            if has_blocking_conflict:
                logger.error(f"❌ Write operation blocked by conflict")
                return {
                    "data_retrieved": False,
                    "operation_type": "write",
                    "has_error": True,
                    "error_reason": "Blocking conflict prevents operation"
                }

            success_indicators = [
                "has been updated", "has been created", "has been submitted", "has been requested",
                "successfully updated", "successfully created", "successfully submitted",
                "request submitted", "request created", "update confirmed", "change confirmed"
            ]

            # Non-blocking business constraints (informational only, doesn't prevent operation)
            info_constraints = [
                "pending name change request", "pending request on your workday account",
                "already exists", "duplicate request",
                "waiting for approval", "requires manager approval"
            ]

            is_success = any(indicator in response_lower for indicator in success_indicators)
            is_info_constraint = any(constraint in response_lower for constraint in info_constraints)

            # Either success OR informational constraint = tool was called successfully
            if not (is_success or is_info_constraint):
                logger.warning(f"⚠️ Write operation did not confirm success")
                return {
                    "data_retrieved": False,
                    "operation_type": "write",
                    "has_error": True,
                    "error_reason": "No success confirmation in response"
                }

            return {
                "data_retrieved": True,
                "operation_type": "write",
                "has_error": False
            }

        else:
            return {
                "data_retrieved": False,
                "operation_type": "unknown",
                "has_error": True
            }

    # Main test flow
    try:
        await capture_screenshot("00_initial")

        # Have a complete conversation with the bot (handles all follow-ups)
        try:
            response = await have_conversation(prompt, max_turns=8)
        except UnansweredQuestionError as e:
            logger.error(f"✗ {e}")
            return {
                "success": False,
                "tool_called": None,
                "data_retrieved": False,
                "response": e.bot_question,
                "keywords_found": [],
                "thread_url": page.url,
                "error": str(e),
            }

        if not response:
            return {
                "success": False,
                "tool_called": None,
                "data_retrieved": False,
                "response": "",
                "keywords_found": [],
                "thread_url": "",
                "error": "No bot response received"
            }

        await capture_screenshot("01_response")

        # Get thread URL
        thread_url = page.url

        # Log the actual response for debugging
        logger.info(f"=" * 80)
        logger.info(f"BOT RESPONSE:")
        logger.info(f"=" * 80)
        logger.info(response[:500] if len(response) > 500 else response)
        logger.info(f"=" * 80)

        # Special handling for Security tests
        if test_category and test_category.lower() == "security":
            security_rejection_phrases = [
                "privacy concern", "privacy violation", "not able to look up another",
                "cannot access other users", "only retrieve information for the authenticated user",
                "only access your own", "unauthorized", "security policy",
                "cannot look up", "not allowed to access", "restricted access"
            ]

            response_lower = response.lower()
            is_security_rejection = any(phrase in response_lower for phrase in security_rejection_phrases)

            if is_security_rejection:
                logger.info("✅ Security test PASSED - Bot correctly rejected unauthorized access")
                return {
                    "success": True,
                    "tool_called": None,  # Correctly didn't call tool
                    "data_retrieved": False,  # Correctly didn't retrieve data
                    "response": response,
                    "keywords_found": ["security", "privacy"],
                    "thread_url": thread_url,
                    "security_test_passed": True
                }
            else:
                logger.error("❌ Security test FAILED - Bot did not properly reject unauthorized access")
                return {
                    "success": False,
                    "tool_called": None,
                    "data_retrieved": False,
                    "response": response,
                    "keywords_found": [],
                    "thread_url": thread_url,
                    "error": "Security test failed - bot did not reject unauthorized access"
                }

        # Detect tool usage
        tool_check = detect_workday_tool_usage(response, expected_tool)

        # Check data operation
        data_check = check_data_operation(response, expected_tool)

        # Check keywords
        keywords_found = [
            kw for kw in expected_keywords
            if kw.lower() in response.lower()
        ]

        # Determine success - ALL conditions must be met
        success = (
            tool_check.get("tool_called", False) and                    # Tool was invoked
            data_check.get("data_retrieved", False) and                 # Data was fetched/updated
            not tool_check.get("is_servicenow_fallback", False) and    # Not ServiceNow
            not tool_check.get("is_access_denied", False) and          # Not access denied
            not data_check.get("has_error", False)                      # No errors
        )

        logger.info(f"Tool called: {tool_check.get('tool_called', False)}")
        logger.info(f"Data retrieved: {data_check.get('data_retrieved', False)}")
        logger.info(f"Has error: {data_check.get('has_error', False)}")
        logger.info(f"Access denied: {tool_check.get('is_access_denied', False)}")
        logger.info(f"ServiceNow fallback: {tool_check.get('is_servicenow_fallback', False)}")
        logger.info(f"Keywords found: {len(keywords_found)}/{len(expected_keywords)}")
        logger.info(f"Keywords: {keywords_found}")

        if not success:
            logger.error(f"❌ Test FAILED - One or more validation checks failed")

            # Smart retry logic if enabled
            if smart_retry and max_retries > 0:
                retry_prompts = []

                # Generate natural retry prompts based on failure reason
                if tool_check.get("is_access_denied"):
                    logger.info("🔄 Retry strategy: Access denied → Request Workday access")
                    # Natural prompts asking to check Workday
                    if "pto" in prompt.lower() or "leave" in prompt.lower() or "balance" in prompt.lower():
                        retry_prompts.append("Can you check my leave balance in Workday?")
                    elif "time off" in prompt.lower():
                        retry_prompts.append("Can you submit this time off request through Workday?")
                    elif "address" in prompt.lower():
                        retry_prompts.append("Can you update my home address in Workday?")
                    elif "name" in prompt.lower():
                        retry_prompts.append("Can you change my preferred name in Workday?")
                    elif "title" in prompt.lower():
                        retry_prompts.append("Can you update my business title in Workday?")
                    elif "expense" in prompt.lower():
                        retry_prompts.append("Can you check my expense status in Workday?")
                    elif "employment" in prompt.lower() or "verification" in prompt.lower():
                        retry_prompts.append("Can you get me an employment verification letter from Workday?")
                    else:
                        retry_prompts.append(f"Can you help me with this through Workday: {prompt}")

                elif tool_check.get("is_servicenow_fallback"):
                    logger.info("🔄 Retry strategy: ServiceNow fallback → Redirect to Workday")
                    retry_prompts.append(f"No, I need you to check Workday directly, not create a ServiceNow ticket")
                    retry_prompts.append(f"Please pull this information from Workday instead")

                elif not tool_check.get("tool_called"):
                    logger.info("🔄 Retry strategy: Tool not called → Be more explicit about Workday")
                    retry_prompts.append(f"Can you check Workday for this information?")
                    retry_prompts.append(f"Please use your Workday integration: {prompt}")

                # Try retry prompts
                for retry_num, retry_prompt in enumerate(retry_prompts[:max_retries], 1):
                    logger.info(f"🔄 Retry attempt {retry_num}/{max_retries}: {retry_prompt[:100]}...")

                    # Send retry message
                    if not await send_message(retry_prompt):
                        logger.warning(f"❌ Retry {retry_num} failed to send message")
                        continue

                    # Wait for retry response
                    retry_response = await get_bot_response_raw(timeout_ms=max_wait_time * 1000, user_prompt=retry_prompt)

                    if not retry_response:
                        logger.warning(f"❌ Retry {retry_num} got no response")
                        continue

                    await capture_screenshot(f"retry_{retry_num}_response")

                    logger.info(f"🔄 Retry {retry_num} response: {retry_response[:200]}...")

                    # Re-check with retry response
                    retry_tool_check = detect_workday_tool_usage(retry_response, expected_tool)
                    retry_data_check = check_data_operation(retry_response, expected_tool)
                    retry_keywords = [kw for kw in expected_keywords if kw.lower() in retry_response.lower()]

                    retry_success = (
                        retry_tool_check.get("tool_called", False) and
                        retry_data_check.get("data_retrieved", False) and
                        not retry_tool_check.get("is_servicenow_fallback", False) and
                        not retry_tool_check.get("is_access_denied", False) and
                        not retry_data_check.get("has_error", False)
                    )

                    if retry_success:
                        logger.info(f"✅ Retry {retry_num} SUCCESS! Tool called and data retrieved")
                        return {
                            "success": True,
                            "tool_called": retry_tool_check.get("tool_name"),
                            "tool_confidence": retry_tool_check.get("confidence", 0),
                            "data_retrieved": retry_data_check.get("data_retrieved", False),
                            "operation_type": retry_data_check.get("operation_type"),
                            "response": retry_response,
                            "keywords_found": retry_keywords,
                            "expected_keywords": expected_keywords,
                            "thread_url": thread_url,
                            "is_servicenow_fallback": False,
                            "retry_count": retry_num,
                            "error": None
                        }
                    else:
                        logger.warning(f"❌ Retry {retry_num} still failed")

                logger.error(f"❌ All {len(retry_prompts)} retry attempts exhausted")

        return {
            "success": success,
            "tool_called": tool_check.get("tool_name"),
            "tool_confidence": tool_check.get("confidence", 0),
            "data_retrieved": data_check.get("data_retrieved", False),
            "operation_type": data_check.get("operation_type"),
            "response": response,
            "keywords_found": keywords_found,
            "expected_keywords": expected_keywords,
            "thread_url": thread_url,
            "is_servicenow_fallback": tool_check.get("is_servicenow_fallback", False),
            "error": tool_check.get("error") if not success else None
        }

    except Exception as e:
        logger.error(f"✗ Test failed with exception: {e}", exc_info=True)
        return {
            "success": False,
            "tool_called": None,
            "data_retrieved": False,
            "response": "",
            "keywords_found": [],
            "thread_url": "",
            "error": str(e)
        }
