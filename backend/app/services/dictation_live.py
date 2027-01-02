"""Dictations that outlive their connection.

A browser names its dictation when it connects. When the connection drops, the dictation is held for
``resume_s``: a browser that comes back takes over and sends again what is not stored yet, so
nothing is lost and nothing is stored twice. One that does not come back (a closed tab) gets what it
sent decoded and stored, as if it had said "stop". Audio stays in memory only.
"""

import asyncio
import logging
from collections.abc import Callable
from typing import Protocol

logger = logging.getLogger(__name__)

Key = tuple[str, str, str]  # user, report, dictation


class ResumableSession(Protocol):
    """What the dictation sessions of both modes offer."""

    @property
    def transcribing(self) -> bool:
        """Whether a recorded pass is being transcribed right now."""
        ...

    async def close(self) -> None:
        """Decode and store what is left."""
        ...

    async def abandon(self) -> int:
        """End without storing more; returns the position up to which audio is dealt with."""
        ...


class LiveDictation:
    """One session on the server and what must happen exactly once when it ends."""

    def __init__(self, session: ResumableSession, on_end: Callable[[], None]) -> None:
        """``on_end`` releases the LLM, which waits while the case is being dictated."""
        self.session = session
        self.taken = False
        self._on_end: Callable[[], None] | None = on_end
        self.waiting: asyncio.Task[None] | None = None

    def end(self) -> None:
        """Run ``on_end`` the first time only."""
        on_end, self._on_end = self._on_end, None
        if on_end is not None:
            on_end()

    async def close(self) -> None:
        """Store what is left and end."""
        try:
            await self.session.close()
        finally:
            self.end()


class LiveDictations:
    """The dictations of this process, by who dictates which case."""

    def __init__(self, resume_s: float) -> None:
        """``resume_s``: how long a dropped dictation waits for its browser."""
        self._resume_s = resume_s
        self._live: dict[Key, LiveDictation] = {}
        self._closing: set[asyncio.Task[None]] = set()

    def add(self, key: Key, live: LiveDictation) -> None:
        """Register a dictation that can be taken over."""
        self._live[key] = live

    def transcribing(self, key: Key) -> bool:
        """Whether taking over means waiting for a pass that is being transcribed."""
        live = self._live.get(key)
        return live is not None and live.session.transcribing

    async def take_over(self, key: Key) -> int:
        """End the dictation's earlier session, if any; returns how far it got for certain."""
        done = 0
        while (live := self._live.pop(key, None)) is not None:
            live.taken = True
            if live.waiting is not None:
                live.waiting.cancel()
            done = max(done, await live.session.abandon())
            live.end()
        return done

    def hold(self, key: Key, live: LiveDictation) -> None:
        """The connection dropped: wait for the browser, then store what it sent."""
        live.waiting = asyncio.create_task(asyncio.sleep(self._resume_s))
        task = asyncio.create_task(self._expire(key, live, live.waiting))
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _expire(self, key: Key, live: LiveDictation, waiting: asyncio.Task[None]) -> None:
        await asyncio.wait([waiting])  # over, or cut short by whoever takes over or stops
        if live.taken:
            return
        try:
            await live.close()
        except Exception as err:  # no traceback: a database error repeats the line
            logger.error("A dropped dictation could not be stored: %s", type(err).__name__)
        finally:
            self.remove(key, live)

    def remove(self, key: Key, live: LiveDictation) -> None:
        """The dictation is over."""
        if self._live.get(key) is live:
            del self._live[key]

    async def stop(self) -> None:
        """The server stops: store now what the dropped dictations hold."""
        for live in list(self._live.values()):
            if live.waiting is not None:
                live.waiting.cancel()
        await asyncio.gather(*self._closing, return_exceptions=True)
