"""SearchBackend protocol + the configured-backend factory.

Backends turn a topic query into a short, speakable coding-problem statement.
The default is keyless web search (``ddgs``); ``bank`` is an offline curated set.
The factory degrades gracefully: a missing/broken ddgs falls back to the bank so
an interview never breaks because the network is down.
"""
from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

from osint import config

logger = logging.getLogger("osint.tools.search")


@runtime_checkable
class SearchBackend(Protocol):
    name: str

    async def search_problem(self, query: str, difficulty: str = "") -> str:
        """Return a short coding-problem statement for ``query``."""
        ...


def build_search_backend(name: str | None = None) -> SearchBackend:
    """Construct the configured backend, falling back to the offline bank."""
    choice = (name or config.SEARCH_BACKEND).lower()

    if choice == "bank":
        from osint.tools.search.bank import BankBackend

        return BankBackend()

    # "ddgs" (default) and any unknown value try keyless web search first.
    try:
        from osint.tools.search.ddgs import DDGSBackend

        return DDGSBackend()
    except Exception:  # noqa: BLE001 - ddgs not installed / import failure
        logger.warning("ddgs backend unavailable; using offline problem bank")
        from osint.tools.search.bank import BankBackend

        return BankBackend()
