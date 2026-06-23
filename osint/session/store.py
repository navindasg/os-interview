"""In-memory session store with a TTL sweeper.

Single-process, keyed by session id — matching osvoice's "providers loaded once,
shared" model. Fine for a local single-user tool; swap for Redis if multi-worker
persistence is ever needed.
"""
from __future__ import annotations

import asyncio
import logging
import time

from osint import config
from osint.session.session import Session

logger = logging.getLogger("osint.session.store")


class SessionStore:
    """Holds active sessions and evicts expired ones on a background sweep."""

    def __init__(
        self, ttl: int = config.SESSION_TTL_SECONDS, sweep: int = config.SESSION_SWEEP_SECONDS
    ) -> None:
        self._sessions: dict[str, Session] = {}
        self._ttl = ttl
        self._sweep = sweep
        self._sweeper: asyncio.Task | None = None

    def add(self, session: Session) -> None:
        self._sessions[session.id] = session

    def get(self, session_id: str | None) -> Session | None:
        if not session_id:
            return None
        return self._sessions.get(session_id)

    def remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def start_sweeper(self) -> None:
        if self._sweeper is None or self._sweeper.done():
            self._sweeper = asyncio.create_task(self._sweep_loop(), name="osint-session-sweep")

    async def stop_sweeper(self) -> None:
        if self._sweeper is not None and not self._sweeper.done():
            self._sweeper.cancel()
            try:
                await self._sweeper
            except asyncio.CancelledError:
                pass
        self._sweeper = None

    async def _sweep_loop(self) -> None:
        while True:
            await asyncio.sleep(self._sweep)
            self._evict_expired()

    def _evict_expired(self) -> None:
        cutoff = time.time() - self._ttl
        expired = [sid for sid, s in self._sessions.items() if s.created_at < cutoff]
        for sid in expired:
            self._sessions.pop(sid, None)
        if expired:
            logger.info("evicted %d expired session(s)", len(expired))
