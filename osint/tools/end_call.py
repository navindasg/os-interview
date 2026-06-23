"""The end_call tool: terminate the interview from the model side.

The model usually ends via the bare ``<<END_CALL>>`` sentinel (handled directly
by the pipeline), but it may also call this tool explicitly; both set the
interview's ``ended`` flag and trigger grading.
"""
from __future__ import annotations

from typing import Any

from osint.tools.base import ToolContext, ToolResult


class EndCallTool:
    """Ends the interview and asks the pipeline to wrap up + grade."""

    name = "end_call"
    description = "End the interview when all questions are covered or the candidate stops."

    async def run(self, ctx: ToolContext, **_: Any) -> ToolResult:
        state = getattr(ctx.session, "state", None)
        if state is not None:
            state.end()
        return ToolResult(text="(interview ended)", end_call=True)
