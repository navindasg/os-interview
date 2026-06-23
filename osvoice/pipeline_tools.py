"""Generic tool-calling pipeline: sentinel parsing over the token stream.

Small local models (e.g. a 4B Gemma) are unreliable at native tool-calling, so
this layer uses an inline *sentinel* protocol the model is told to emit:

* ``<<TOOL>>{"name": "...", "args": {...}}<<END>>`` — call a blocking tool. The
  pipeline pauses, runs an injected executor, feeds the result back, and lets the
  model continue the SAME turn.
* ``<<END_CALL>>`` — end the call. Any text streamed before it is still spoken;
  the end is signalled after speech finishes.

The parser sits between the LLM and the clause aggregator (via the base
``_token_source`` seam), so sentinel characters never reach TTS and never enter
the spoken-text history. The scanning core (:func:`scan`) is a pure function so
it is trivial to unit-test without a model. No interview logic lives here.
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator, Awaitable, Callable, Final

from osvoice.metrics import LLM_FIRST_TOKEN, TurnTimer
from osvoice.pipeline import Pipeline

logger = logging.getLogger("osvoice.pipeline_tools")

_TOOL_OPEN: Final = "<<TOOL>>"
_TOOL_CLOSE: Final = "<<END>>"
_END_CALL: Final = "<<END_CALL>>"

# Parsed-event tags returned by `scan`.
TEXT: Final = "text"
TOOL: Final = "tool"
END_CALL: Final = "end_call"

# An executor turns (name, args, session) into a result object exposing `.text`
# (fed back into the turn) and an optional `.end_call` bool. Kept duck-typed so
# osvoice stays free of interview-layer types.
ToolExecutor = Callable[[str, dict, Any], Awaitable[Any]]


def scan(buf: str) -> tuple[list[tuple[str, Any]], str]:
    """Pull complete events off the front of ``buf``; return (events, leftover).

    Events are ``(TEXT, str)``, ``(TOOL, raw_json_str)`` or ``(END_CALL, None)``.
    ``leftover`` is the minimal tail that might still be the start of a sentinel
    (an incomplete opener, or an open ``<<TOOL>>`` body awaiting ``<<END>>``);
    feed it back prepended to the next delta. Pure and synchronous.
    """
    events: list[tuple[str, Any]] = []
    while True:
        idx = buf.find("<<")
        if idx == -1:
            # No sentinel start in sight. Hold back only a lone trailing "<", which
            # the next delta could complete into "<<".
            if buf.endswith("<"):
                if len(buf) > 1:
                    events.append((TEXT, buf[:-1]))
                return events, "<"
            if buf:
                events.append((TEXT, buf))
            return events, ""

        if idx > 0:  # text before "<<" can never be part of a sentinel
            events.append((TEXT, buf[:idx]))
            buf = buf[idx:]

        if buf.startswith(_TOOL_OPEN):
            close = buf.find(_TOOL_CLOSE, len(_TOOL_OPEN))
            if close == -1:
                return events, buf  # body incomplete; hold whole block
            events.append((TOOL, buf[len(_TOOL_OPEN):close]))
            buf = buf[close + len(_TOOL_CLOSE):]
            continue
        if buf.startswith(_END_CALL):
            events.append((END_CALL, None))
            buf = buf[len(_END_CALL):]
            continue
        if buf.startswith(_TOOL_CLOSE):
            # A stray close marker with no matching open: swallow it so the
            # sentinel text is never spoken.
            buf = buf[len(_TOOL_CLOSE):]
            continue
        # Not a full marker. If it could still become one, hold and wait.
        if any(marker.startswith(buf) for marker in (_TOOL_OPEN, _END_CALL, _TOOL_CLOSE)):
            return events, buf
        # A literal "<<" that cannot open a sentinel: emit it and scan on.
        events.append((TEXT, "<<"))
        buf = buf[2:]


def parse_tool_call(raw: str) -> tuple[str | None, dict]:
    """Parse a ``<<TOOL>>`` body into ``(name, args)``; ``(None, {})`` on garbage."""
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("dropping malformed tool call %r: %s", raw, exc)
        return None, {}
    if not isinstance(obj, dict):
        return None, {}
    name = obj.get("name")
    args = obj.get("args", {})
    if not isinstance(name, str) or not isinstance(args, dict):
        return None, {}
    return name, args


class ToolCallingPipeline(Pipeline):
    """A Pipeline that interprets tool/end-call sentinels in the model output.

    Pass ``tool_executor`` to run blocking tools; without it, tool sentinels are
    stripped and logged as no-ops (end-call still works). Everything else —
    history, barge-in, metrics — is inherited unchanged.
    """

    def __init__(self, *args: Any, tool_executor: ToolExecutor | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._tool_executor = tool_executor

    async def _token_source(
        self, spoken: list[str], timer: TurnTimer | None
    ) -> AsyncIterator[str]:
        """Drive (possibly several) LLM calls per turn, stripping sentinels.

        Clean text from every call is yielded into the single aggregator/TTS pass
        so speech is continuous across a tool pause. Only clean text is appended
        to ``spoken`` (the assistant history entry), never sentinel syntax.
        """
        tool_msgs: list[dict[str, str]] = []
        first_call = True
        while True:
            messages = self._messages()
            if tool_msgs:
                messages = [
                    *messages,
                    {"role": "assistant", "content": "".join(spoken)},
                    *tool_msgs,
                ]
            # A pending blocking tool ends this stream and re-invokes the LLM;
            # end-call ends the whole turn. A malformed tool call is dropped
            # in-place and we keep consuming the SAME stream (no re-invoke), so a
            # garbage sentinel can never trigger a duplicate-output loop.
            pending: tuple[str, dict] | None = None
            async for kind, payload in self._strip(
                self._stream_deltas(messages, timer if first_call else None)
            ):
                if kind == TEXT:
                    spoken.append(payload)
                    yield payload
                elif kind == END_CALL:
                    self._call_ended = True
                    return  # closing remark already streamed; flag now set
                else:  # TOOL
                    name, parsed_args = parse_tool_call(payload)
                    if name is None:
                        continue  # malformed: skip, keep consuming this stream
                    pending = (name, parsed_args)
                    break
            first_call = False

            if pending is None:
                return  # model finished with no pending tool

            # Blocking tool: pause, execute, feed the result back, continue.
            name, parsed_args = pending
            result = await self._run_tool(name, parsed_args)
            if result is None:
                tool_msgs.append(_tool_message(name, "(tool unavailable)"))
                continue
            if getattr(result, "end_call", False):
                self._call_ended = True
                return
            tool_msgs.append(_tool_message(name, getattr(result, "text", "")))

    async def _run_tool(self, name: str, args: dict) -> Any:
        """Invoke the injected executor; return its result or None on failure."""
        if self._tool_executor is None:
            logger.info("tool %r requested but no executor configured", name)
            return None
        try:
            return await self._tool_executor(name, args, self.session)
        except Exception:  # noqa: BLE001 - a tool failure must not kill the turn
            logger.exception("tool %r failed", name)
            return None

    async def _strip(self, deltas: AsyncIterator[str]) -> AsyncIterator[tuple[str, Any]]:
        """Yield parsed events from a delta stream, buffering across deltas."""
        buf = ""
        async for delta in deltas:
            buf += delta
            events, buf = scan(buf)
            for event in events:
                yield event
        if buf:  # leftover at end of stream: an incomplete sentinel becomes text
            if buf.startswith("<<"):
                logger.warning("flushing incomplete control sentinel as text: %r", buf)
            yield (TEXT, buf)

    async def _stream_deltas(
        self, messages: list[dict[str, str]], timer: TurnTimer | None
    ) -> AsyncIterator[str]:
        """Stream raw LLM deltas; mark first-token latency on the first call only."""
        first = True
        async for delta in self._lm.stream(messages):
            if first:
                first = False
                if timer is not None:
                    timer.mark(LLM_FIRST_TOKEN)
            yield delta


def _tool_message(name: str, text: str) -> dict[str, str]:
    """A user-role message carrying a tool result (robust for small models)."""
    return {"role": "user", "content": f"[result of tool '{name}']\n{text}"}
