"""Tests for the generic tool-calling sentinel layer in osvoice.pipeline_tools.

Covers the pure scanner (`scan`) across delta boundaries and the
`ToolCallingPipeline` end-to-end with fake providers: sentinels must never reach
TTS or history, end-call must flag the call, and a blocking tool must pause,
execute, and let the model continue the same turn.
"""
from __future__ import annotations

from typing import Any, AsyncIterator

from osvoice.contracts import Transcript
from osvoice.pipeline import ASSISTANT_TEXT, CALL_ENDED, PipelineEvent
from osvoice.pipeline_tools import END_CALL, TEXT, TOOL, ToolCallingPipeline, scan


# --- pure scanner --------------------------------------------------------------


def _drive(chunks: list[str]) -> tuple[list[tuple[str, Any]], str]:
    """Feed chunks one at a time through `scan`, carrying the buffer forward."""
    buf = ""
    events: list[tuple[str, Any]] = []
    for chunk in chunks:
        buf += chunk
        new, buf = scan(buf)
        events.extend(new)
    return events, buf


def test_scan_plain_text_passes_through() -> None:
    events, leftover = _drive(["Hello ", "there, ", "how are you?"])
    assert leftover == ""
    assert "".join(t for k, t in events if k == TEXT) == "Hello there, how are you?"


def test_scan_tool_call_split_across_deltas() -> None:
    events, leftover = _drive(
        ["Let me check", ". ", "<<TO", "OL>>", '{"name":"s",', '"args":{"q":"x"}}', "<<END>>", " done."]
    )
    assert leftover == ""
    text = "".join(t for k, t in events if k == TEXT)
    assert text == "Let me check.  done."  # sentinel stripped, surrounding text kept
    tools = [t for k, t in events if k == TOOL]
    assert len(tools) == 1
    assert '"name":"s"' in tools[0]


def test_scan_end_call_split_across_deltas() -> None:
    events, leftover = _drive(["Bye now. ", "<<END", "_CALL>>"])
    assert leftover == ""
    assert any(k == END_CALL for k, _ in events)
    assert "".join(t for k, t in events if k == TEXT) == "Bye now. "


def test_scan_literal_double_angle_is_not_a_sentinel() -> None:
    events, leftover = _drive(["a << b ", "<< c"])
    assert leftover == ""
    assert "".join(t for k, t in events if k == TEXT) == "a << b << c"


def test_scan_holds_partial_opener_until_resolved() -> None:
    # A lone "<<" with no following chars must be held, not emitted.
    new, buf = scan("hi <<")
    assert "".join(t for k, t in new if k == TEXT) == "hi "
    assert buf == "<<"


def test_scan_swallows_stray_close_marker() -> None:
    # A bare <<END>> with no matching <<TOOL>> must never be spoken.
    events, leftover = _drive(["Hello ", "<<END>>", " world"])
    assert leftover == ""
    text = "".join(t for k, t in events if k == TEXT)
    assert text == "Hello  world"
    assert "<<" not in text and "END>>" not in text


def test_scan_holds_partial_close_marker_across_deltas() -> None:
    events, leftover = _drive(["ok ", "<<EN", "D>>", " next"])
    assert leftover == ""
    text = "".join(t for k, t in events if k == TEXT)
    assert text == "ok  next"
    assert "<<" not in text


# --- ToolCallingPipeline end-to-end -------------------------------------------


class FakeSTT:
    def __init__(self, text: str) -> None:
        self._text = text

    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, audio: AsyncIterator[bytes]) -> AsyncIterator[Transcript]:
        async for _ in audio:
            pass
        yield Transcript(self._text, is_final=True)


class ScriptedLLM:
    """Yields a scripted token list per call, so multi-call turns are testable."""

    def __init__(self, responses: list[list[str]]) -> None:
        self._responses = responses
        self.calls: list[list[dict]] = []

    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, messages: list[dict]) -> AsyncIterator[str]:
        self.calls.append(messages)
        for token in self._responses[len(self.calls) - 1]:
            yield token


class FakeTTS:
    async def load(self) -> None: ...
    async def aclose(self) -> None: ...

    async def stream(self, text: AsyncIterator[str]) -> AsyncIterator[bytes]:
        async for clause in text:
            yield clause.encode("utf-8")


class ToolReply:
    def __init__(self, text: str, end_call: bool = False) -> None:
        self.text = text
        self.end_call = end_call


async def _silent_audio() -> AsyncIterator[bytes]:
    yield b"\x00\x00" * 8


def _collect_events(sink: list[PipelineEvent]):
    async def emit(event: PipelineEvent) -> None:
        sink.append(event)

    return emit


async def _drain(pipeline) -> bytes:
    out = bytearray()
    while not pipeline.outbound.empty():
        out += pipeline.outbound.get_nowait()
    return bytes(out)


async def test_end_call_sentinel_flags_call_and_is_not_spoken() -> None:
    events: list[PipelineEvent] = []
    lm = ScriptedLLM([["Thanks for your time", ". ", "Take care", ". ", "<<END_CALL>>"]])
    pipeline = ToolCallingPipeline(
        stt=FakeSTT("that's all"), lm=lm, tts=FakeTTS(), emit=_collect_events(events)
    )

    await pipeline.run_turn(_silent_audio())
    spoken_audio = (await _drain(pipeline)).decode("utf-8")

    assert "END_CALL" not in spoken_audio
    assert "Thanks for your time" in spoken_audio and "Take care" in spoken_audio
    assert pipeline.call_ended is True
    assert CALL_ENDED in [e.kind for e in events]
    assistant = next(e for e in events if e.kind == ASSISTANT_TEXT)
    assert "<<" not in assistant.text


async def test_blocking_tool_pauses_executes_and_continues() -> None:
    events: list[PipelineEvent] = []
    lm = ScriptedLLM(
        [
            ["Let me look that up", ". ", "<<TOOL>>", '{"name": "web_search", "args": {"query": "two sum"}}', "<<END>>"],
            [" Here is the problem", ". "],
        ]
    )
    seen: list[tuple[str, dict]] = []

    async def executor(name: str, args: dict, session: Any) -> ToolReply:
        seen.append((name, args))
        return ToolReply(text="Two Sum: return indices of two numbers adding to target.")

    pipeline = ToolCallingPipeline(
        stt=FakeSTT("give me a coding problem"),
        lm=lm,
        tts=FakeTTS(),
        emit=_collect_events(events),
        tool_executor=executor,
    )

    await pipeline.run_turn(_silent_audio())
    spoken_audio = (await _drain(pipeline)).decode("utf-8")

    assert seen == [("web_search", {"query": "two sum"})]
    assert len(lm.calls) == 2  # re-invoked after the tool
    assert "TOOL" not in spoken_audio and "<<" not in spoken_audio
    assert "Let me look that up" in spoken_audio
    assert "Here is the problem" in spoken_audio
    # the tool result was fed back into the second call's messages
    assert any("Two Sum" in m.get("content", "") for m in lm.calls[1])
    assert pipeline.call_ended is False


async def test_malformed_tool_call_is_dropped_not_spoken() -> None:
    # A malformed <<TOOL>> body must be stripped (not spoken) and must not invoke
    # the executor; generation simply continues.
    events: list[PipelineEvent] = []
    lm = ScriptedLLM([["Let me check", ". ", "<<TOOL>>", "{not valid json", "<<END>>", " anyway, moving on", ". "]])
    called: list = []

    async def executor(name, args, session):
        called.append(name)
        return ToolReply(text="should not happen")

    pipeline = ToolCallingPipeline(
        stt=FakeSTT("hi"), lm=lm, tts=FakeTTS(), emit=_collect_events(events), tool_executor=executor
    )
    await pipeline.run_turn(_silent_audio())
    spoken = (await _drain(pipeline)).decode("utf-8")

    assert called == []                       # malformed call never executed
    assert "<<" not in spoken and "TOOL" not in spoken
    assert "Let me check" in spoken and "moving on" in spoken
