"""Keyless web-search backend for coding problems (DuckDuckGo via ``ddgs``).

``ddgs`` is synchronous, so the blocking call runs in a thread with a timeout;
on any failure (network down, no results) we raise so the factory can fall back
to the offline bank. Importing this module requires the ``ddgs`` package.
"""
from __future__ import annotations

import asyncio
import logging

from osint import config

logger = logging.getLogger("osint.tools.search.ddgs")

# Importing at module top means build_search_backend's try/except catches a
# missing dependency and falls back to the offline bank.
from ddgs import DDGS  # noqa: E402


class DDGSBackend:
    """Fetches a coding problem statement from web search results."""

    name = "ddgs"

    async def search_problem(self, query: str, difficulty: str = "") -> str:
        # The query is model-controlled; bound its length before sending it out.
        search = f"{query[:120].strip()} coding interview problem".strip()
        try:
            results = await asyncio.wait_for(
                asyncio.to_thread(self._search, search),
                timeout=config.SEARCH_TIMEOUT_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001 - any search failure -> offline bank
            logger.warning("web search failed for %r: %s; using offline bank", search, exc)
            from osint.tools.search.bank import BankBackend

            return await BankBackend().search_problem(query, difficulty)
        return _format(results, query)

    @staticmethod
    def _search(query: str) -> list[dict]:
        with DDGS(timeout=config.SEARCH_TIMEOUT_SECONDS) as ddgs:
            return list(ddgs.text(query, max_results=config.SEARCH_MAX_RESULTS))


def _format(results: list[dict], query: str) -> str:
    """Turn raw search hits into one short, speakable problem prompt."""
    if not results:
        return (
            f"I couldn't find a specific problem for '{query}', so let's do one from "
            "memory: reverse the words in a sentence in place. Walk me through it."
        )
    top = results[0]
    title = str(top.get("title", "")).strip()
    body = " ".join(str(top.get("body", "")).split())[:400]
    return f"Here's a problem on {query}: {title}. {body}".strip()
