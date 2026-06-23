"""The fetch_coding_problem tool: pull a real problem for the candidate.

Delegates to a pluggable :class:`SearchBackend`, stashes the fetched problem on
the session (so later turns and grading have context), and returns the statement
for the interviewer to read aloud.
"""
from __future__ import annotations

from typing import Any

from osint.tools.base import ToolContext, ToolResult
from osint.tools.search.backend import SearchBackend


class FetchCodingProblemTool:
    """Fetches a coding problem statement via the configured search backend."""

    name = "fetch_coding_problem"
    description = (
        "Fetch a real coding problem to pose to the candidate "
        "(args: query=topic, optional difficulty=easy|medium|hard)."
    )

    def __init__(self, backend: SearchBackend) -> None:
        self._backend = backend

    async def run(
        self, ctx: ToolContext, query: str = "", difficulty: str = "", **_: Any
    ) -> ToolResult:
        topic = str(query).strip() or "data structures"
        problem = await self._backend.search_problem(topic, str(difficulty).strip())
        if hasattr(ctx.session, "active_problem"):
            ctx.session.active_problem = problem
        return ToolResult(text=problem)
