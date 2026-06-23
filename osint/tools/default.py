"""Assemble the default interview tool registry (end_call + coding problem)."""
from __future__ import annotations

from osint.tools.coding_problem import FetchCodingProblemTool
from osint.tools.end_call import EndCallTool
from osint.tools.registry import ToolRegistry
from osint.tools.search.backend import build_search_backend


def build_default_registry(backend_name: str | None = None) -> ToolRegistry:
    """Registry with end_call and fetch_coding_problem (search backend pluggable)."""
    registry = ToolRegistry()
    registry.register(EndCallTool())
    registry.register(FetchCodingProblemTool(build_search_backend(backend_name)))
    return registry
