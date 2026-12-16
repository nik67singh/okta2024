"""Dex's Slack App Home tab.

Both halves of the surface live here: the Block Kit builders (pure, no I/O, so
views can be asserted on directly) and the handler that publishes them and
serves their clicks. Reached from ``slack_events.py``: publish on
``app_home_opened``, and run a chicklet click as an ordinary agent turn. The
``action_id`` constants are imported there too, for interactivity dispatch.

Data classification: Okta Restricted — resolves Slack users to Okta identities,
mints account-link tokens, and renders the user's name and ServiceNow tickets.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from observability import get_logger

from app.connectors.base import ConnectorTokenRejectedError
from app.services.session import RefIdRefreshError, refresh_ref_id_if_stale
from app.services.slack_link import build_account_link_url

if TYPE_CHECKING:
    from collections.abc import Sequence

    import redis as _redis

    from app.core.config import Settings
    from app.services.auth_store import AuthStore
    from app.services.slack_agent import SlackAgentRunner
    from app.services.slack_client import SlackClient
    from app.services.slack_repository import SlackRepository

logger = get_logger(__name__)

# A resource indicator copied from the setup docs but never filled in. Config
# ships these as templates, and `exchange_all` only guards against the EMPTY
# string — so an unreplaced template reaches Okta and comes back
# `invalid_target: 'resource' is invalid or not supported`. Treating it as
# unconfigured is what stops us advertising a connector that cannot work.
_PLACEHOLDER_MARKERS = ("<", ">")

# STS errors meaning "Okta does not recognise this resource", so the connector
# cannot be connected no matter how the config looks. Keyed off the error the
# exchange actually returned rather than a hardcoded connector list, so a
# connector starts appearing on its own once Okta is configured for it.
_UNSUPPORTED_ERROR_MARKERS = ("invalid_target", "not supported")

# ── Rendering (pure: no I/O, no Slack calls) ──────────────────────────

@dataclass(frozen=True)
class Ticket:
    """One ServiceNow ticket, already normalized by the connector.

    Mirrors the dicts ``ServiceNowConnector.get_tickets`` returns, so the caller
    maps straight across without this module knowing about ServiceNow.
    """

    number: str
    short_description: str
    status: str
    created_at: str
    url: str
    domain: str


@dataclass(frozen=True)
class TicketSection:
    """What to render for My tickets, including the states that have no rows.

    ``connected=False`` means ServiceNow is not linked, which is a different
    message from "linked but you have no recent tickets" — and both differ from
    ``loading``, the first phase of the two-phase publish.
    """

    tickets: tuple[Ticket, ...] = ()
    connected: bool = True
    loading: bool = False
    failed: bool = False


@dataclass(frozen=True)
class ConnectionStatus:
    """One connector's display metadata plus whether this user has linked it.

    Flattens what the caller assembles from two places — ``ConnectorRegistry``
    (name/description) and ``user_record["connector_statuses"]``
    (connected) — so this module stays free of both.
    """

    connector_id: str
    name: str
    description: str
    connected: bool

# Prefix, not a literal action_id: Slack rejects a view whose action_ids are not
# unique (`invalid_arguments`, "already exists"), so each chicklet appends its
# index. Dispatch matches on the prefix; the clicked prompt still travels in the
# button `value`, which is what gets allow-listed.
HOME_PROMPT_ACTION_PREFIX = "home:prompt:"
HOME_SIGN_IN_ACTION_ID = "home:sign_in"
# Suffixed with the connector id, for the same action_id-uniqueness reason as the
# chicklets. Both are `url` buttons, so the click is acked and otherwise ignored.
HOME_CONNECT_ACTION_PREFIX = "home:connect:"
HOME_MANAGE_ALL_ACTION_ID = "home:manage_all"
HOME_VIEW_TICKETS_ACTION_ID = "home:view_tickets"

# Web UI paths every page link is built from. Only the PATH is fixed here — the
# host comes from FRONTEND_URL, which cicd/ci.yaml sets per environment
# (one.dev.atko.ai / one.uat.atko.ai / one.atko.ai, localhost:3000 in dev). So a
# new environment needs no change here.
_CONNECTIONS_PATH = "/connectors"
_TICKETS_PATH = "/tickets"

# Section headings, shared by the signed-in builders and the signed-out
# skeleton so the two states cannot drift apart. ":link:" stands in for the web
# UI's WorkflowsIcon — Slack's emoji set has no match for it, and a hosted image
# is not available to a section heading the way it is to a card icon.
_TICKETS_HEADING = "*🎟 My tickets*"
_CONNECTIONS_HEADING = "*🔗 Connect tools*"

# The product name as users see it on this surface. The web UI calls itself Okta
# One; in Slack the same product is Dex, which is the agent they are talking to.
_PRODUCT_NAME = "Dex"

# The tickets render as a single `table` block, so the row count costs nothing
# against the 100-block view limit; the cap is a readability choice, pending a
# number from the design team. Slack has no scrollable sub-region, so overflow
# lives behind "View N more". Counts always reflect the FULL list, not this slice.
_MAX_TICKET_ROWS = 5

# Long titles are cut so one ticket cannot make the table very tall or push it
# toward Slack's 10,000-character cap across all cells.
_MAX_TITLE_CHARS = 80

_TICKET_TABLE_HEADERS = ("Ticket", "Title", "Status", "Domain", "Opened")

# ServiceNow returns numeric state codes even with sysparm_display_value=true.
# Mirrors normalizeStatus in
# frontend/src/components/MyTickets/components/TicketsTable/TicketsTable.tsx —
# keep in sync so both surfaces label a ticket identically.
_TICKET_STATUS_LABELS = {
    "1": "New",
    "2": "In Progress",
    "3": "On Hold",
    "6": "Resolved",
    "7": "Closed",
    "8": "Cancelled",
}

# Display order of statuses in the counts line: open, in progress, ready, closed.
# Labels keep their original wording; the text forms are what HR and
# customer-service cases return instead of numeric codes. Anything not listed
# sorts after these, alphabetically.
_TICKET_STATUS_ORDER = (
    "New",
    "Open",
    "In Progress",
    "Work in Progress",
    "On Hold",
    "Ready",
    "Resolved",
    "Closed",
    "Closed Complete",
    "Closed Incomplete",
    "Closed Skipped",
    "Cancelled",
)

# Slack's documented card/carousel ceilings.
_MAX_CARD_TITLE = 150
_MAX_CARD_BODY = 200
_MAX_CAROUSEL_CARDS = 10

# Mirrors SUGGESTIONS in frontend/src/components/InitialPromptForm/InitialPromptForm.tsx.
# Clicking one starts a brand-new conversation with that text — see
# SlackHomeHandler.handle_prompt_click.
PROMPTS = (
    "What are my options for live IT support?",
    "What is the Okta Voice survey?",
    "Help with 2027 Open Enrollment",
)

# Mirrors WelcomeModal.tsx — keep the copy identical across surfaces.
_INTRO = "I bring the employee experience together and save you time by:"
_INTRO_BULLETS = (
    "Answering IT, People, and Travel & Expense questions",
    "Creating incidents and HR tickets on your behalf",
)

# Mirrors REPORT_INCIDENT_URL / FEEDBACK_IDEAS_URL in
# frontend/src/components/Navigation/components/ContactMenuButton.tsx.
_REPORT_INCIDENT_URL = (
    "https://okta.service-now.com/lighthouse"
    "?id=sc_cat_item&sys_id=534f4a19dbfe0110de5bef92ca961996"
)
_FEEDBACK_IDEAS_URL = (
    "https://oktainc.atlassian.net/servicedesk/customer/portal/3438/group/3543/create/4101"
)

# Slack truncates button labels around 30 characters even though the hard cap is
# 75, so the prompts above are kept short rather than relying on the limit.
_MAX_BUTTON_TEXT_LEN = 75


def first_name_of(full_name: str) -> str:
    """Leading word of a display name, or '' when there isn't one.

    Matches getGreeting in InitialPromptForm.tsx, which also greets on the first
    word only.
    """
    return full_name.strip().split(" ")[0] if full_name.strip() else ""


def prompt_for_value(value: str) -> str | None:
    """Resolve a clicked chicklet's button ``value`` back to its prompt text.

    An allow-list, not a passthrough: ``value`` arrives from the client and is
    about to be fed to the agent as a user message, so the index is resolved
    against :data:`PROMPTS` rather than trusting any text in the payload. None
    means "not one of ours" and is the caller's reject signal.
    """
    try:
        index = int(value)
    except (TypeError, ValueError):
        return None
    return PROMPTS[index] if 0 <= index < len(PROMPTS) else None


def greeting_for(first_name: str, *, tz_offset: int | None = None) -> str:
    """Time-of-day greeting, in the VIEWER's local time.

    Mirrors getGreeting in
    frontend/src/components/InitialPromptForm/InitialPromptForm.tsx — keep the
    thresholds in sync so both surfaces greet the same way.

    That one runs in the browser, so `new Date()` is already local. The Home tab
    renders server-side in UTC, so the offset has to be supplied (Slack's
    ``users.info`` carries it as ``tz_offset``, in seconds). Without it we'd tell
    a US user "Good evening" over their afternoon, so an unknown offset drops the
    time of day rather than guessing at it.
    """
    if tz_offset is None:
        return f"Hi {first_name}. What can I help with?" if first_name else "Hi. What can I help with?"

    hour = (datetime.now(UTC) + timedelta(seconds=tz_offset)).hour
    time_of_day = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    return (
        f"Good {time_of_day}, {first_name}. What can I help with?"
        if first_name
        else f"Good {time_of_day}. What can I help with?"
    )


def _header(text: str) -> dict[str, Any]:
    return {"type": "header", "text": {"type": "plain_text", "text": text}}


def _intro_blocks() -> list[dict[str, Any]]:
    """The greeting's supporting copy — identical in both auth states."""
    bullets = "\n".join(f"• {bullet}" for bullet in _INTRO_BULLETS)
    return [{"type": "section", "text": {"type": "mrkdwn", "text": f"{_INTRO}\n{bullets}"}}]


def web_page_url(okta_one_url: str, path: str) -> str:
    """Join the configured web UI base with one of the paths above.

    Strips a trailing slash off the base — FRONTEND_URL is operator-supplied, and
    "https://one.atko.ai/" would otherwise yield a double-slashed path.
    """
    return f"{okta_one_url.rstrip('/')}{path}"


def _link_button(text: str, url: str, *, action_id: str | None = None) -> dict[str, Any]:
    """A button that opens ``url``.

    Slack still delivers a ``block_actions`` payload for a ``url`` button, so an
    ``action_id`` is only set where we want to recognise the click; the rest are
    acked and ignored.
    """
    button: dict[str, Any] = {
        "type": "button",
        "text": {"type": "plain_text", "text": text[:_MAX_BUTTON_TEXT_LEN]},
        "url": url,
    }
    if action_id:
        button["action_id"] = action_id
    return button


def _prompt_blocks() -> list[dict[str, Any]]:
    """The chicklet row. ``value`` is the index into :data:`PROMPTS`."""
    return [
        {
            "type": "actions",
            "block_id": "home_prompts",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "text": prompt[:_MAX_BUTTON_TEXT_LEN]},
                    "action_id": f"{HOME_PROMPT_ACTION_PREFIX}{index}",
                    "value": str(index),
                }
                for index, prompt in enumerate(PROMPTS)
            ],
        }
    ]


def _signed_out_section_blocks() -> list[dict[str, Any]]:
    """The section skeleton shown before sign-in.

    Headings with "sign in to see this" copy rather than hidden sections, so an
    unlinked user can tell what connecting would give them. Mirrors the signed-in
    view's section order, headings, and heading/body block split.
    """
    blocks: list[dict[str, Any]] = []
    for heading, body in (
        (_TICKETS_HEADING, "Sign in to view all my tickets"),
        (_CONNECTIONS_HEADING, "Sign in to view all the connections"),
    ):
        blocks.extend(
            [
                {"type": "section", "text": {"type": "mrkdwn", "text": heading}},
                {"type": "context", "elements": [{"type": "mrkdwn", "text": body}]},
                {"type": "divider"},
            ]
        )
    return blocks


def status_label(status: str) -> str:
    """Human-readable ticket status. Unknown codes pass through unchanged."""
    return _TICKET_STATUS_LABELS.get(status.strip(), status.strip())


def _format_opened(created_at: str) -> str:
    """ServiceNow's display date as "Sep 17, 2026", or unchanged if unparseable.

    ServiceNow returns "YYYY-MM-DD HH:MM:SS" with sysparm_display_value, but the
    exact format follows the instance's locale settings — so a parse failure is
    expected rather than exceptional, and the raw value is more useful than "".
    """
    raw = created_at.strip()
    if not raw:
        return ""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw.split(".")[0], fmt).strftime("%b %-d, %Y")
        except ValueError:
            continue
    return raw


def _ticket_counts_line(tickets: Sequence[Ticket]) -> str:
    """Counts by actual status, e.g. "1 New · 10 Cancelled".

    Derived from the real statuses present rather than forced into fixed
    open/closed buckets — a list with no cancelled tickets must not claim "0
    cancelled". Ordered by ``_TICKET_STATUS_ORDER`` so the line is stable across
    publishes.
    """
    counts: dict[str, int] = {}
    for ticket in tickets:
        label = status_label(ticket.status) or "Unknown"
        counts[label] = counts.get(label, 0) + 1

    def rank(item: tuple[str, int]) -> tuple[int, str]:
        label = item[0]
        known = label in _TICKET_STATUS_ORDER
        return (_TICKET_STATUS_ORDER.index(label) if known else len(_TICKET_STATUS_ORDER), label)

    return " · ".join(f"{n} {label}" for label, n in sorted(counts.items(), key=rank))


def _table_text(text: str, *, bold: bool = False) -> dict[str, Any]:
    """A table cell holding plain text, optionally bold (used for the header row)."""
    element: dict[str, Any] = {"type": "text", "text": text or " "}
    if bold:
        element["style"] = {"bold": True}
    return {
        "type": "rich_text",
        "elements": [{"type": "rich_text_section", "elements": [element]}],
    }


def _table_link(text: str, url: str) -> dict[str, Any]:
    return {
        "type": "rich_text",
        "elements": [
            {
                "type": "rich_text_section",
                "elements": [{"type": "link", "url": url, "text": text}],
            }
        ],
    }


def _truncate_title(title: str) -> str:
    title = title.strip()
    if len(title) <= _MAX_TITLE_CHARS:
        return title
    return title[: _MAX_TITLE_CHARS - 1].rstrip() + "…"


def _ticket_table(tickets: Sequence[Ticket]) -> dict[str, Any]:
    """One native `table` block: a header row, then a row per ticket."""
    rows: list[list[dict[str, Any]]] = [
        [_table_text(label, bold=True) for label in _TICKET_TABLE_HEADERS]
    ]
    for ticket in tickets:
        rows.append(
            [
                _table_link(ticket.number, ticket.url),
                _table_text(_truncate_title(ticket.short_description)),
                _table_text(status_label(ticket.status)),
                _table_text(ticket.domain),
                _table_text(_format_opened(ticket.created_at)),
            ]
        )
    return {
        "type": "table",
        "block_id": "home_tickets_table",
        "rows": rows,
        # Only Title wraps; the other columns are short and stay on one line.
        "column_settings": [
            {"align": "left"},
            {"align": "left", "is_wrapped": True},
            {"align": "left"},
            {"align": "left"},
            {"align": "left"},
        ],
    }


def _tickets_blocks(section: TicketSection, *, okta_one_url: str) -> list[dict[str, Any]]:
    """The My tickets section, in whichever of its five states applies."""
    heading = _TICKETS_HEADING

    if section.loading:
        body = "_Loading your tickets…_"
    elif not section.connected:
        body = "Connect ServiceNow to see your tickets here."
    elif section.failed:
        body = "_Couldn't load your tickets just now._"
    elif not section.tickets:
        body = "No tickets in the last 90 days."
    else:
        body = _ticket_counts_line(section.tickets)

    # The body line is a `context` block, not a second line in the heading's
    # section: that is the block the per-ticket Status/Domain/Opened rows use, so
    # the counts line reads at the same weight as the metadata it summarises.
    blocks: list[dict[str, Any]] = [
        {"type": "section", "text": {"type": "mrkdwn", "text": heading}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": body}]},
    ]

    if not section.tickets:
        return blocks

    blocks.append(_ticket_table(section.tickets[:_MAX_TICKET_ROWS]))
    # Counted against the FULL list, so the label names the tickets the user
    # cannot see here rather than the ones already on screen.
    remaining = len(section.tickets) - _MAX_TICKET_ROWS
    label = (
        f"View {remaining} more {'ticket' if remaining == 1 else 'tickets'} in {_PRODUCT_NAME}"
        if remaining > 0
        else f"View tickets in {_PRODUCT_NAME}"
    )
    blocks.append(
        {
            "type": "actions",
            "block_id": "home_tickets_more",
            "elements": [
                _link_button(
                    label,
                    web_page_url(okta_one_url, _TICKETS_PATH),
                    action_id=HOME_VIEW_TICKETS_ACTION_ID,
                )
            ],
        }
    )
    return blocks


def _connection_card(
    *,
    connector_id: str,
    name: str,
    description: str,
    connected: bool,
    connections_url: str,
) -> dict[str, Any]:
    """One connector as a ``card`` for the Connections carousel.

    A connected connector gets status text and **no button**: Slack has no
    disabled-button state, so a greyed "Connected" pill as drawn in the mock is
    not renderable. Disconnected ones get the Connect button.

    ``actions`` is a bare array of buttons, NOT an ``actions`` block — verified
    against the API, which rejects the block form with "must provide an object".
    """
    card: dict[str, Any] = {
        "type": "card",
        "block_id": f"home_connection_{connector_id}",
        # Name only — no icon. The registry's emoji read as emoji rather than
        # product logos, and Slack renders a card title in a heavier weight
        # anyway, so the text carries it. `title` is plain_text, so mrkdwn bold
        # is not available here. Real logos would need `icon` with a hosted
        # image URL (verified to work) or `slack_icon` from Slack's own set.
        "title": {"type": "plain_text", "text": name[:_MAX_CARD_TITLE]},
        "body": {"type": "mrkdwn", "text": description[:_MAX_CARD_BODY]},
    }
    if connected:
        card["subtext"] = {"type": "mrkdwn", "text": ":white_check_mark: Connected"}
    else:
        card["actions"] = [
            {
                "type": "button",
                "text": {"type": "plain_text", "text": "Connect"},
                "url": connections_url,
                "action_id": f"{HOME_CONNECT_ACTION_PREFIX}{connector_id}",
                "style": "primary",
            }
        ]
    return card


def _connections_blocks(
    connectors: Sequence[ConnectionStatus], *, okta_one_url: str
) -> list[dict[str, Any]]:
    """The Connect tools section: heading, connected count, and a card carousel.

    Returns [] when no connectors are registered, so the heading never appears
    over an empty carousel — Slack requires a carousel to hold at least one card.
    """
    if not connectors:
        return []

    connections_url = web_page_url(okta_one_url, _CONNECTIONS_PATH)
    connected_count = sum(1 for c in connectors if c.connected)
    # Unconnected first: a card the user can act on is worth more than one
    # already done, and the carousel only shows the first two without scrolling.
    # Stable within each group — ties keep the registry's order.
    ordered = sorted(connectors, key=lambda c: c.connected)
    blocks: list[dict[str, Any]] = [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"{_CONNECTIONS_HEADING}\n"
                    f"{connected_count}/{len(connectors)} connections connected"
                ),
            },
            "accessory": _link_button(
                "Manage all", connections_url, action_id=HOME_MANAGE_ALL_ACTION_ID
            ),
        },
        {
            "type": "carousel",
            "block_id": "home_connections",
            "elements": [
                _connection_card(
                    connector_id=c.connector_id,
                    name=c.name,
                    description=c.description,
                    connected=c.connected,
                    connections_url=connections_url,
                )
                # Slack caps a carousel at 10 cards.
                for c in ordered[:_MAX_CAROUSEL_CARDS]
            ],
        },
    ]
    return blocks


def _feedback_links_blocks(*, okta_one_url: str) -> list[dict[str, Any]]:
    """External links, identical in both auth states."""
    return [
        _header("Contact us"),
        {
            "type": "actions",
            "block_id": "home_feedback_links",
            "elements": [
                _link_button("Report an issue", _REPORT_INCIDENT_URL),
                _link_button("Feedback & Ideas", _FEEDBACK_IDEAS_URL),
                _link_button(f"{_PRODUCT_NAME} on web", okta_one_url),
            ],
        },
    ]


def build_home_view(
    *,
    first_name: str,
    okta_one_url: str,
    connectors: Sequence[ConnectionStatus] = (),
    tickets: TicketSection | None = None,
    tz_offset: int | None = None,
) -> dict[str, Any]:
    """The signed-in Home tab.

    Each section is optional and renders independently, so one of them being
    unavailable never blanks the rest of the page. Their own headings carry
    them — the sections are self-describing, so an umbrella heading above
    just added a level of nesting.

    ``tickets=None`` omits My tickets entirely; pass ``TicketSection(loading=True)``
    for the first phase of the two-phase publish.

    ``tz_offset`` is the viewer's UTC offset in seconds; None falls back to a
    greeting with no time of day. See :func:`greeting_for`.
    """
    greeting = greeting_for(first_name, tz_offset=tz_offset)
    ticket_blocks = _tickets_blocks(tickets, okta_one_url=okta_one_url) if tickets else []
    connection_blocks = _connections_blocks(connectors, okta_one_url=okta_one_url)

    sections: list[dict[str, Any]] = []
    if ticket_blocks:
        sections.extend([*ticket_blocks, {"type": "divider"}])
    if connection_blocks:
        sections.extend([*connection_blocks, {"type": "divider"}])

    blocks = [
        _header(greeting),
        *_intro_blocks(),
        *_prompt_blocks(),
        *sections,
        *_feedback_links_blocks(okta_one_url=okta_one_url),
    ]
    return {"type": "home", "blocks": blocks}


def build_signed_out_home_view(*, link_url: str, okta_one_url: str) -> dict[str, Any]:
    """The Home tab for a user who has not linked their Okta account.

    No name is shown: we genuinely have none before linking, since the name comes
    from the Okta token rather than Slack.
    """
    blocks = [
        _header("Hi, I am Dex. What can I help with?"),
        *_intro_blocks(),
        {
            "type": "actions",
            "block_id": "home_sign_in",
            "elements": [
                {
                    **_link_button("Sign in", link_url, action_id=HOME_SIGN_IN_ACTION_ID),
                    "style": "primary",
                }
            ],
        },
        *_signed_out_section_blocks(),
        *_feedback_links_blocks(okta_one_url=okta_one_url),
    ]
    return {"type": "home", "blocks": blocks}


# ── Publishing and clicks ─────────────────────────────────────────────

# Connector id backing the My tickets section.
_SERVICENOW = "servicenow"

# Larger than any ref_id TTL, so refresh_ref_id_if_stale cannot take its
# "still fresh" fast path — see _reexchange_servicenow_token.
_FORCE_REFRESH_BUFFER_SECONDS = 10**9


def _is_offerable(connector: Any, *, connected: bool, status_error: str = "") -> bool:
    """True when this connector is worth showing a card for.

    Already connected wins outright — the user demonstrably has it, so whatever
    config produced that is good enough.

    Otherwise it must be able to *become* connected. Two things rule that out,
    and both have to be checked:

    1. No real ``resource_indicator`` — empty, or a config template nobody filled
       in (``<your-okta-domain>``). ``exchange_all`` only guards the empty case,
       so a template reaches Okta and fails there.
    2. The last STS exchange came back ``invalid_target``, i.e. Okta does not
       recognise the resource even though one is configured. This is how Workday
       presents today: a real-looking ORN that Okta rejects. Mirrors the web UI,
       which shows ServiceNow and labels Workday "[Coming soon]"
       (frontend/src/components/ConnectorModal/ConnectorModal.tsx).

    A Connect button that can never succeed is worse than no card at all.
    """
    if connected:
        return True
    resource = str(getattr(connector, "resource_indicator", "") or "")
    if not resource or any(m in resource for m in _PLACEHOLDER_MARKERS):
        return False
    return not any(marker in status_error for marker in _UNSUPPORTED_ERROR_MARKERS)


class SlackHomeHandler:
    """Publishes the App Home tab and handles its interactions."""

    def __init__(
        self,
        *,
        slack_client: SlackClient,
        slack_repo: SlackRepository,
        auth_store: AuthStore,
        settings: Settings,
        agent_runner: SlackAgentRunner,
        registry: Any = None,
        redis_client: _redis.Redis | None = None,
        delegation: Any = None,
    ) -> None:
        self._slack = slack_client
        self._repo = slack_repo
        self._auth_store = auth_store
        self._settings = settings
        self._agent = agent_runner
        # Connector display metadata for the Connections cards. Loosely typed to
        # match how okta_auth/registry are passed elsewhere on the Slack path.
        # None simply omits the section rather than failing the publish.
        self._registry = registry
        # Both only needed to force an STS re-exchange when ServiceNow rejects a
        # stored token; absent, a rejected token degrades to "not connected".
        self._redis = redis_client
        self._delegation = delegation

    async def publish(self, *, enterprise_id: str, slack_user_id: str) -> None:
        """Render and publish this user's Home tab.

        Published in two phases: everything that is already in hand goes up
        immediately, then the ServiceNow-backed tickets replace the placeholder
        once they arrive. Fetching first would hold the whole page behind three
        Table API queries on every tab open.

        Both phases are safe here because the transport has already acked Slack
        (see ``SlackSocketRunner._on_request``), so there is no request deadline
        to race — only the user's patience.

        Never raises: a failed publish would otherwise surface only as an
        unhandled socket-task error, and an empty Home tab is not worth taking
        anything else down for. Slack re-fires ``app_home_opened`` on every visit,
        so the next open retries by itself.
        """
        # Which phase a failure belongs to. Same handling either way, but the
        # outcomes differ for the user — an empty tab versus one stuck on
        # "Loading your tickets…" — so the log has to tell them apart.
        phase = "page"
        try:
            resolved = await self._resolve_user(
                enterprise_id=enterprise_id, slack_user_id=slack_user_id
            )
            if resolved is None:
                await self._slack.publish_home_view(
                    user_id=slack_user_id,
                    view=self._signed_out_view(
                        enterprise_id=enterprise_id, slack_user_id=slack_user_id
                    ),
                )
                return
            user_sub, user_record = resolved

            connectors = self._connection_statuses(user_record)
            servicenow_token = self._servicenow_token(user_record)
            # Deliberately uncached: the Home tab is opened rarely compared with
            # the chat window, so one Tier-4 call per open beats owning a cache.
            tz_offset = await self._slack.get_user_tz_offset(user_id=slack_user_id)
            # A ref_id expiring (15-min TTL) leaves no token even though the user
            # IS connected, so "expect tickets" keys off their connector status
            # rather than off having a token in hand. Without this, anyone who
            # opened the tab more than 15 minutes after signing in would be told
            # to connect ServiceNow — which they already had.
            expect_tickets = bool(servicenow_token) or self._is_connected(
                user_record, _SERVICENOW
            )

            # Phase 1 — no network beyond Slack itself.
            await self._slack.publish_home_view(
                user_id=slack_user_id,
                view=self._signed_in_view(
                    user_record=user_record,
                    connectors=connectors,
                    tickets=TicketSection(loading=True)
                    if expect_tickets
                    else TicketSection(connected=False),
                    tz_offset=tz_offset,
                ),
            )
            if not expect_tickets:
                # Nothing to wait for: the "connect ServiceNow" copy is final.
                return

            # Phase 2 — tickets. A ServiceNow outage does not reach here:
            # ``_fetch_tickets`` absorbs it into a failed/not-connected section,
            # so the page stays up with a note. Only a Slack publish failure does.
            phase = "tickets"
            section = await self._fetch_tickets(
                servicenow_token, user_record=user_record, user_sub=user_sub
            )
            await self._slack.publish_home_view(
                user_id=slack_user_id,
                view=self._signed_in_view(
                    user_record=user_record,
                    connectors=connectors,
                    tickets=section,
                    tz_offset=tz_offset,
                ),
            )
        except Exception as exc:
            logger.warning(
                "Could not publish Slack App Home",
                slack_user=slack_user_id[:12],
                phase=phase,
                error=str(exc),
            )

    async def _fetch_tickets(
        self, token: str, *, user_record: dict[str, Any], user_sub: str
    ) -> TicketSection:
        """This user's recent ServiceNow tickets, as a renderable section.

        Reuses ``ServiceNowConnector.get_tickets`` — the same call the web UI's
        ``/connectors/servicenow/tickets`` endpoint makes — rather than adding a
        second query or an HTTP hop through our own API. ``get_tickets`` already
        queries the three tables concurrently, skips individual failures, and
        returns newest-first normalized rows.

        Mirrors the web router's retry: a rejected token gets ONE forced STS
        re-exchange and a second attempt. Stored connector tokens outlive their
        usefulness, and the Home tab is often the first thing a user opens — so
        waiting for a chat turn to refresh the ref_id would show a spurious
        "couldn't load" to someone whose tickets the web UI lists fine.
        """
        connector = self._registry.get(_SERVICENOW) if self._registry else None
        if connector is None:
            return TicketSection(connected=False)
        if not token:
            # No token because the ref_id aged out, not because they are
            # unconnected — re-exchange before concluding anything.
            token = await self._reexchange_servicenow_token(
                user_record=user_record, user_sub=user_sub
            )
            if not token:
                return TicketSection(connected=False)
        try:
            rows = await connector.get_tickets(token)
        except ConnectorTokenRejectedError:
            logger.info("ServiceNow token rejected — re-exchanging for Slack App Home")
            fresh = await self._reexchange_servicenow_token(
                user_record=user_record, user_sub=user_sub
            )
            if not fresh:
                return TicketSection(connected=False)
            try:
                rows = await connector.get_tickets(fresh)
            except Exception as exc:
                logger.info("Slack App Home tickets failed after re-exchange", error=str(exc))
                return TicketSection(failed=True)
        except Exception as exc:
            logger.info("Could not fetch Slack App Home tickets", error=str(exc))
            return TicketSection(failed=True)
        return TicketSection(
            tickets=tuple(
                Ticket(
                    number=str(r.get("number", "")),
                    short_description=str(r.get("short_description", "")),
                    status=str(r.get("status", "")),
                    created_at=str(r.get("created_at", "")),
                    url=str(r.get("url", "")),
                    domain=str(r.get("domain", "")),
                )
                for r in rows
            )
        )

    async def _reexchange_servicenow_token(
        self, *, user_record: dict[str, Any], user_sub: str
    ) -> str:
        """Force a fresh STS exchange and return the new ServiceNow token, or ''.

        The web path does this through ``_reexchange_tokens``, which lives in
        ``api/v1/routers/auth.py`` — services must not import from routers, so
        this uses the service-layer equivalent in ``session.py``.

        ``buffer_seconds`` is deliberately huge: the function's fast path returns
        the existing ref_id when its TTL still exceeds the buffer, and a token
        can be REJECTED while its ref_id TTL is perfectly healthy. A buffer
        larger than any possible TTL is what turns the call into "refresh now".
        """
        if self._redis is None:
            # Not wired (tests, or a caller that opted out) — nothing to refresh
            # with, so the honest answer is "not connected".
            logger.debug("No redis client for the ServiceNow re-exchange")
            return ""
        try:
            await refresh_ref_id_if_stale(
                redis_client=self._redis,
                session_id=f"slack-home:{user_sub}",
                session_data=user_record,
                token_store=self._auth_store.connector_refs,
                registry=self._registry,
                settings=self._settings,
                buffer_seconds=_FORCE_REFRESH_BUFFER_SECONDS,
                user_store=self._auth_store.users,
                user_sub=user_sub,
                delegation=self._delegation,
            )
        except RefIdRefreshError as exc:
            # Consent genuinely missing or Dex authorization gone — "not
            # connected" is the honest state, and the Connect prompt is actionable.
            logger.info("Could not re-exchange the ServiceNow token", reason=str(exc))
            return ""
        except Exception as exc:
            logger.warning("ServiceNow re-exchange failed unexpectedly", error=str(exc))
            return ""
        # refresh_ref_id_if_stale mutates user_record's token_ref_id in place.
        return self._servicenow_token(user_record)

    @staticmethod
    def _is_connected(user_record: dict[str, Any], connector_id: str) -> bool:
        """Whether this user has linked ``connector_id``, per their last STS run."""
        entry = (user_record.get("connector_statuses") or {}).get(connector_id) or {}
        return bool(entry.get("connected"))

    def _servicenow_token(self, user_record: dict[str, Any]) -> str:
        """ServiceNow token for this user from their stored ref_id, or ''.

        The cheap path. A rejected token is handled by
        :meth:`_reexchange_servicenow_token`, matching the web router.
        """
        ref_id = str(user_record.get("token_ref_id") or "")
        if not ref_id:
            return ""
        try:
            return self._auth_store.connector_refs.resolve_token(ref_id, _SERVICENOW) or ""
        except Exception as exc:
            logger.warning("Could not resolve the ServiceNow token", error=str(exc))
            return ""

    async def _resolve_user(
        self, *, enterprise_id: str, slack_user_id: str
    ) -> tuple[str, dict[str, Any]] | None:
        """This user's ``(user_sub, credential record)``, or None when signed out.

        The sub is returned alongside the record because a forced STS
        re-exchange needs it, and re-deriving it would mean a second lookup.

        The identity lookup IS the auth-state check. A linked user whose Redis
        credential record has aged out counts as signed out, matching
        ``SlackAgentRunner._run_turn`` — they have to re-link before Dex can act
        for them either way.
        """
        user_sub = await self._repo.get_user_sub(
            enterprise_id=enterprise_id, slack_user_id=slack_user_id
        )
        if not user_sub:
            return None
        user_record = await self._auth_store.users.get(user_sub)
        return (user_sub, user_record) if user_record else None

    def _signed_out_view(self, *, enterprise_id: str, slack_user_id: str) -> dict[str, Any]:
        return build_signed_out_home_view(
            link_url=build_account_link_url(
                auth_store=self._auth_store,
                settings=self._settings,
                enterprise_id=enterprise_id,
                slack_user_id=slack_user_id,
            ),
            okta_one_url=self._settings.frontend_url,
        )

    def _signed_in_view(
        self,
        *,
        user_record: dict[str, Any],
        connectors: list[ConnectionStatus],
        tickets: TicketSection,
        tz_offset: int | None = None,
    ) -> dict[str, Any]:
        name = str((user_record.get("user") or {}).get("name", ""))
        return build_home_view(
            first_name=first_name_of(name),
            okta_one_url=self._settings.frontend_url,
            connectors=connectors,
            tickets=tickets,
            tz_offset=tz_offset,
        )

    def _connection_statuses(self, user_record: dict[str, Any]) -> list[ConnectionStatus]:
        """Pair each registered connector with this user's link state.

        The registry is the source of truth for WHICH connectors exist and how
        they are labelled; ``connector_statuses`` only says whether this user has
        linked one. A connector missing from that dict has simply never been
        exchanged for this user, which is "not connected".

        Connectors we cannot actually offer are dropped rather than rendered as
        permanently-failing Connect buttons — see :func:`_is_offerable`.
        """
        if self._registry is None:
            return []
        statuses = user_record.get("connector_statuses") or {}
        out: list[ConnectionStatus] = []
        for connector in self._registry.all():
            entry = statuses.get(connector.id) or {}
            connected = bool(entry.get("connected"))
            if not _is_offerable(
                connector, connected=connected, status_error=str(entry.get("error") or "")
            ):
                logger.debug(
                    "Hiding Slack App Home connection card — connector not offerable",
                    connector=connector.id,
                )
                continue
            out.append(
                ConnectionStatus(
                    connector_id=connector.id,
                    name=connector.name,
                    description=connector.description,
                    connected=connected,
                )
            )
        return out

    async def handle_prompt_click(
        self,
        *,
        enterprise_id: str,
        slack_user_id: str,
        value: str,
    ) -> None:
        """Start a new conversation from a chicklet click.

        Slack offers no way to type into the composer from a Home tab, so the
        prompt is posted into the DM as a real message and the agent runs against
        it. Posting it is also what makes the click visible — otherwise an answer
        would appear with no question above it.

        Deliberately posted with no ``thread_ts`` so the new message anchors its
        own session: ``_resolve_thread`` finds no mapping for that ``ts`` and
        creates a fresh LangGraph thread, which is what "starts a new chat" means
        here.
        """
        prompt = prompt_for_value(value)
        if prompt is None:
            # Not one of ours. The value reaches the agent as a user message, so
            # an unrecognised one is dropped rather than passed through.
            logger.warning(
                "Ignoring unknown Slack App Home prompt value",
                slack_user=slack_user_id[:12],
                value=value[:32],
            )
            return

        try:
            channel_id = await self._slack.open_dm(user_id=slack_user_id)
            posted = await self._slack.post_message(channel=channel_id, text=prompt)
        except Exception as exc:
            logger.warning(
                "Could not open the Slack App Home prompt conversation",
                slack_user=slack_user_id[:12],
                error=str(exc),
            )
            return

        thread_ts = str(posted.get("ts", ""))
        if not thread_ts:
            logger.warning("Slack returned no ts for the App Home prompt message")
            return

        # Called directly rather than waiting for the message event our own post
        # generates: that event is bot-authored, so _is_app_authored suppresses
        # it. Which is what we want — otherwise the turn would run twice.
        await self._agent.handle_message(
            enterprise_id=enterprise_id,
            slack_user_id=slack_user_id,
            channel_id=channel_id,
            thread_ts=thread_ts,
            text=prompt,
            channel_type="im",
            # Dex authored the thread root, so Slack would otherwise attribute
            # the session to the bot.
            session_initiator_id=slack_user_id,
        )
