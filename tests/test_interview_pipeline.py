"""End-to-end InterviewPipeline test with fake providers + a fake heavy model.

Drives a full multi-turn interview to completion and asserts the deterministic
state updates, the progress/terminal events, auto-end, and asynchronous grading.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from osvoice.contracts import Transcript
from osvoice.pipeline import ASSISTANT_TEXT, CALL_ENDED, PipelineEvent

from osint.interview.pipeline import PROGRESS, RESULT, InterviewPipeline
from osint.questions.schema import Question
from osint.session.session import new_session
from osint.tools.default import build_default_registry


class FakeSTT:
    def __init__(self, finals: list[str]) -> None:
        self._finals = finals
        self._i = 0

    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, audio: AsyncIterator[bytes]) -> AsyncIterator[Transcript]:
        async for _ in audio:
            pass
        text = self._finals[self._i] if self._i < len(self._finals) else ""
        self._i += 1
        yield Transcript(text, is_final=True)


class ScriptedLLM:
    def __init__(self, responses: list[list[str]]) -> None:
        self._responses = responses
        self._i = 0

    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, messages: list[dict]) -> AsyncIterator[str]:
        tokens = self._responses[self._i] if self._i < len(self._responses) else ["...", ". "]
        self._i += 1
        for token in tokens:
            yield token


class FakeTTS:
    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, text: AsyncIterator[str]) -> AsyncIterator[bytes]:
        async for clause in text:
            yield clause.encode("utf-8")


class FakeHeavy:
    async def chat_json(self, system: str, user: str, schema: dict, *, options: Any = None) -> dict:
        return {
            "overall_score": 7,
            "summary": "Solid across the board.",
            "dimensions": [{"name": "technical_depth", "score": 7, "note": "good"}],
            "strengths": ["clear communication"],
            "weaknesses": ["shallow on failure modes"],
        }


async def _silent_audio() -> AsyncIterator[bytes]:
    yield b"\x00\x00" * 8


def _emit_into(sink: list[PipelineEvent]):
    async def emit(event: PipelineEvent) -> None:
        sink.append(event)

    return emit


def _pipeline(events, finals, responses):
    questions = (
        Question("q1", "Tell me about sharding.", "system_design", "medium",
                 expected_signals=("partitioning",)),
        Question("q2", "Design a rate limiter.", "system_design", "hard",
                 expected_signals=("token bucket",)),
    )
    session = new_session(questions, role_summary="Senior backend role.")
    pipeline = InterviewPipeline(
        stt=FakeSTT(finals),
        lm=ScriptedLLM(responses),
        tts=FakeTTS(),
        emit=_emit_into(events),
        session=session,
        heavy=FakeHeavy(),
        registry=build_default_registry("bank"),
    )
    return pipeline, session


async def test_full_interview_runs_to_completion_and_grades() -> None:
    events: list[PipelineEvent] = []
    finals = [
        "I'm ready to begin.",
        "I sharded the write path by tenant id and rebalanced with consistent hashing.",
        "I'd use a token bucket with atomic counters across shards.",
    ]
    responses = [
        ["Welcome! Tell me about sharding", ". "],
        ["Great. Now, design a rate limiter", ". "],
        ["Thanks, that's all for today", ". "],
    ]
    pipeline, session = _pipeline(events, finals, responses)

    for _ in range(3):
        await pipeline.run_turn(_silent_audio())

    # Let the background grading task finish.
    for _ in range(10):
        await asyncio.sleep(0)
        if session.grade is not None:
            break

    # Deterministic state: both questions asked + answered, transcript complete.
    assert session.state.all_asked() is True
    assert "q1" in session.state.answered and "q2" in session.state.answered
    assert len(session.state.transcript) == 6  # 3 user + 3 assistant
    assert session.state.ended is True

    kinds = [e.kind for e in events]
    assert kinds.count(PROGRESS) == 3          # one progress update per turn
    assert CALL_ENDED in kinds                 # call ended after the wrap-up turn
    assert ASSISTANT_TEXT in kinds

    # Grading produced a normalized grade, delivered on the session + as an event.
    assert session.grade is not None
    assert 1 <= session.grade["overall_score"] <= 10
    assert RESULT in [e.kind for e in events]
    result_event = next(e for e in events if e.kind == RESULT)
    assert result_event.data["summary"] == "Solid across the board."


async def test_user_end_call_between_turns_grades() -> None:
    # Simulate the transport calling pipeline.end_call() (the End button) with no
    # turn in flight — grading must still run.
    events: list[PipelineEvent] = []
    pipeline, session = _pipeline(events, finals=[], responses=[])

    pipeline.end_call()
    for _ in range(10):
        await asyncio.sleep(0)
        if session.grade is not None:
            break

    assert pipeline.call_ended is True
    assert session.state.ended is True
    assert session.grade is not None


async def test_model_initiated_end_call_triggers_grading() -> None:
    events: list[PipelineEvent] = []
    finals = ["I actually need to stop here, sorry."]
    responses = [["No problem, thanks for your time", ". ", "<<END_CALL>>"]]
    pipeline, session = _pipeline(events, finals, responses)

    await pipeline.run_turn(_silent_audio())
    for _ in range(10):
        await asyncio.sleep(0)
        if session.grade is not None:
            break

    assert session.state.ended is True
    assert session.grade is not None
    assert CALL_ENDED in [e.kind for e in events]
    # the sentinel was not spoken
    audio = b"".join(
        # reconstruct spoken text from assistant_text event
        e.text.encode() for e in events if e.kind == ASSISTANT_TEXT
    )
    assert b"END_CALL" not in audio
