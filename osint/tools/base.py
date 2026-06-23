"""Tool contracts shared by the interview tools.

A ``Tool`` is an async callable run by the registry's executor when the live
model emits a sentinel (see osvoice.pipeline_tools). It reads/writes per-session
state through :class:`ToolContext` and returns a :class:`ToolResult` whose
``text`` is fed back into the model's next turn and whose ``end_call`` flag can
terminate the interview. Kept dependency-light (no Ollama/MLX) and duck-typed on
``session`` to avoid import cycles.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ToolResult:
    """Outcome of a tool call. ``text`` re-enters the turn; ``end_call`` ends it."""

    text: str = ""
    end_call: bool = False


@dataclass
class ToolContext:
    """What a tool may touch: the active session (and via it, the interview state)."""

    session: Any  # osint.session.session.Session; tools reach state via session.state


@runtime_checkable
class Tool(Protocol):
    """An interview tool. ``run`` accepts whatever args the model supplied."""

    name: str
    description: str

    async def run(self, ctx: ToolContext, **args: Any) -> ToolResult:
        ...
