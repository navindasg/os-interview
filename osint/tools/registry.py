"""Tool registry + the executor adapter for the tool-calling pipeline.

The registry maps a tool name to its :class:`Tool`. ``make_executor`` returns the
``(name, args, session) -> ToolResult`` coroutine that
``osvoice.pipeline_tools.ToolCallingPipeline`` expects, isolating the pipeline
from interview-specific types.
"""
from __future__ import annotations

import logging

from osint.tools.base import Tool, ToolContext, ToolResult

logger = logging.getLogger("osint.tools.registry")


class ToolRegistry:
    """A small name -> Tool table with prompt and executor helpers."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> "ToolRegistry":
        self._tools[tool.name] = tool
        return self

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def describe(self) -> str:
        """A short bullet list of available tools for the system prompt."""
        if not self._tools:
            return ""
        lines = [f"- {tool.name}: {tool.description}" for tool in self._tools.values()]
        return "[AVAILABLE TOOLS]\n" + "\n".join(lines)

    def make_executor(self):
        """Return the async executor wired into the tool-calling pipeline."""

        async def executor(name: str, args: dict, session) -> ToolResult:
            tool = self._tools.get(name)
            if tool is None:
                logger.info("model requested unknown tool %r", name)
                return ToolResult(text=f"(unknown tool '{name}')")
            ctx = ToolContext(session=session)
            try:
                return await tool.run(ctx, **(args or {}))
            except TypeError as exc:  # bad args from the model -> degrade, don't crash
                logger.warning("tool %r called with bad args %r: %s", name, args, exc)
                return ToolResult(text=f"(could not run '{name}': bad arguments)")

        return executor
