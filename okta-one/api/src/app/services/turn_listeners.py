"""Fan-out for completed agent turns.

A turn taken in the web UI may need to reach other surfaces — a thread started in
Slack has to stay in step there, and the same will be true of whatever channel
comes next. Rather than the streaming router knowing about each of those, it
announces a finished turn here and this module hands it to whoever registered.

The dependency arrow matters: generic request handling must not import a specific
surface. Listeners are registered at startup (see ``app.main``) beside the rest of
that surface's wiring, so a channel that is switched off simply never registers —
there is no second place encoding whether it is enabled.

Dispatch is fire-and-forget and never raises. The browser already has its answer by
this point, so a slow or broken listener must not delay the response or fail the
turn that triggered it.

Data classification: Okta Restricted — ``CompletedTurn`` carries conversation
content and the user's identity.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from observability import get_logger

if TYPE_CHECKING:
    from app.api.v1.schemas import Source

logger = get_logger(__name__)

# Surfaces a turn can originate on. Used both as ``CompletedTurn.origin`` and as a
# listener's own name, so the registry can skip handing a surface its own turn.
ORIGIN_WEB = "web"
ORIGIN_SLACK = "slack"


@dataclass(frozen=True)
class CompletedTurn:
    """One finished question-and-answer exchange on a thread.

    Frozen because it is handed to several listeners: one mutating it would
    silently change what the others receive.

    ``question`` is the user's input already rendered to text — a v2 HITL form
    submission arrives as field values rather than a sentence, and resolving that
    is the caller's job, not each listener's.

    ``sources`` stays a list of ``Source`` rather than anything surface-shaped, so
    each listener renders citations in its own format.

    ``origin`` is the surface the turn was taken on. Every surface announces its own
    turns, so without it the surface that produced one would receive it back and
    echo the user's own message at them.
    """

    thread_id: str
    user_sub: str
    question: str
    answer: str
    origin: str
    sources: list[Source] | None = None


# Takes a turn, does whatever that surface needs, raises nothing the caller cares
# about. Async because every listener so far is network-bound.
TurnListener = Callable[[CompletedTurn], Awaitable[None]]


class TurnListeners:
    """Holds the registered listeners and fans completed turns out to them."""

    def __init__(self) -> None:
        self._listeners: list[tuple[str, TurnListener]] = []
        # Strong references to in-flight work. Without these the event loop may
        # garbage-collect a task before it runs, which is the same reason the
        # router keeps ``_title_tasks``.
        self._tasks: set[asyncio.Task[None]] = set()

    def register(self, surface: str, listener: TurnListener) -> None:
        """Add the listener for ``surface``. Called at startup, once per surface.

        ``surface`` must match the ``origin`` that surface stamps on the turns it
        announces, which is what stops it receiving its own back.
        """
        self._listeners.append((surface, listener))
        logger.info("Registered turn listener", surface=surface, total=len(self._listeners))

    def __len__(self) -> int:
        return len(self._listeners)

    def dispatch(self, turn: CompletedTurn) -> None:
        """Hand ``turn`` to every OTHER surface, concurrently, without waiting.

        Skipping the originating surface here rather than inside each listener keeps
        the rule in one place: a new surface cannot forget it and echo at its own
        users.

        One listener failing must not stop the others, so each gets its own task and
        its own exception boundary.
        """
        for surface, listener in self._listeners:
            if surface == turn.origin:
                continue
            task = asyncio.create_task(self._run(surface, listener, turn))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _run(self, surface: str, listener: TurnListener, turn: CompletedTurn) -> None:
        try:
            await listener(turn)
        except Exception as exc:
            # Swallowed deliberately: this runs detached from the request, so an
            # escaping exception would surface only as an unhandled task error.
            logger.warning(
                "Turn listener failed",
                surface=surface,
                thread_id=turn.thread_id,
                error=str(exc),
            )
