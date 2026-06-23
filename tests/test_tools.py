"""Tests for the interview tools: registry/executor, end_call, coding problem."""
from __future__ import annotations

from osint.questions.schema import Question
from osint.session.session import new_session
from osint.tools.base import ToolContext, ToolResult
from osint.tools.coding_problem import FetchCodingProblemTool
from osint.tools.default import build_default_registry
from osint.tools.end_call import EndCallTool
from osint.tools.registry import ToolRegistry
from osint.tools.search.bank import BankBackend


def _session():
    questions = (Question("q1", "Q?", "coding", "easy"),)
    return new_session(questions, role_summary="role")


async def test_bank_backend_returns_relevant_problem() -> None:
    backend = BankBackend()
    text = await backend.search_problem("array two sum hashing", "easy")
    assert "Two Sum" in text


async def test_registry_describe_and_executor_route() -> None:
    registry = ToolRegistry().register(EndCallTool())
    assert "end_call" in registry.describe()

    executor = registry.make_executor()
    session = _session()
    result = await executor("end_call", {}, session)
    assert isinstance(result, ToolResult)
    assert result.end_call is True
    assert session.state.ended is True


async def test_executor_unknown_tool_is_graceful() -> None:
    executor = ToolRegistry().make_executor()
    result = await executor("does_not_exist", {"x": 1}, _session())
    assert result.end_call is False
    assert "unknown" in result.text.lower()


async def test_end_call_tool_ends_interview() -> None:
    session = _session()
    result = await EndCallTool().run(ToolContext(session=session))
    assert result.end_call is True
    assert session.state.ended is True


async def test_fetch_coding_problem_stashes_on_session() -> None:
    session = _session()
    tool = FetchCodingProblemTool(BankBackend())
    result = await tool.run(ToolContext(session=session), query="lru cache design", difficulty="medium")
    assert result.text
    assert session.active_problem == result.text
    assert result.end_call is False


def test_default_registry_has_both_tools() -> None:
    registry = build_default_registry("bank")  # offline backend, no network
    assert set(registry.names()) == {"end_call", "fetch_coding_problem"}
