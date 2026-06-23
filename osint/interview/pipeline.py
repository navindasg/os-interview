"""InterviewPipeline: the live voice interview turn-runner.

Subclasses osvoice's tool-calling pipeline and overrides three seams:

* ``_messages`` — rebuild the system prompt fresh from interview state each turn
  (the deterministic compaction: durable knowledge lives here, so only a tiny raw
  history window is kept).
* ``_transcribe`` — stash the candidate's final transcript for bookkeeping.
* ``_finish_response`` — run deterministic end-of-turn bookkeeping, emit progress,
  auto-end when the interview is over, and kick off asynchronous grading.

Grading runs off the voice path as a background task and is delivered both as a
``result`` event and via the session (for ``GET /result/{id}``).
"""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator, Final

from osvoice.metrics import TurnTimer
from osvoice.pipeline import PipelineEvent
from osvoice.pipeline_tools import ToolCallingPipeline

from osint import config
from osint.grading.grade import grade_interview
from osint.interview.compaction import apply_turn_bookkeeping
from osint.interview.prompt_builder import build_system_prompt
from osint.llm.heavy import HeavyModel
from osint.session.session import Session
from osint.tools.registry import ToolRegistry

logger = logging.getLogger("osint.interview.pipeline")

# osint-specific event kinds (the transport serializes any kind generically).
PROGRESS: Final = "progress"
RESULT: Final = "result"

# Strong references to detached grading tasks. The event loop holds only a weak
# reference to a bare create_task(), so without this a grading task can be
# garbage-collected (silently cancelled) before it finishes.
_GRADING_TASKS: set = set()


class InterviewPipeline(ToolCallingPipeline):
    """One live interview, bound to a session and the shared heavy/live models."""

    def __init__(
        self,
        *,
        stt,
        lm,
        tts,
        emit,
        session: Session,
        heavy: HeavyModel,
        registry: ToolRegistry,
        history_turns: int = config.HISTORY_TURNS,
        metrics: bool = False,
    ) -> None:
        super().__init__(
            stt=stt,
            lm=lm,
            tts=tts,
            emit=emit,
            system_prompt="",  # unused: _messages is overridden
            history_turns=history_turns,
            metrics=metrics,
            session=session,
            tool_executor=registry.make_executor(),
        )
        self._session = session
        self.state = session.state
        self._heavy = heavy
        self._tools_note = registry.describe()
        self._last_user_text = ""
        self._grading_started = False

    # --- prompt projection ----------------------------------------------------

    def _messages(self) -> list[dict[str, str]]:
        """System prompt rebuilt from state each turn + the small raw window."""
        system = build_system_prompt(
            self.state, role_summary=self._session.role_summary, tools_note=self._tools_note
        )
        return [{"role": "system", "content": system}, *(dict(m) for m in self._history)]

    # --- capture the candidate's answer --------------------------------------

    async def _transcribe(self, audio_in: AsyncIterator[bytes], timer: TurnTimer | None):
        final = await super()._transcribe(audio_in, timer)
        self._last_user_text = final.text.strip() if final and final.text else ""
        return final

    # --- deterministic end-of-turn bookkeeping + finalize --------------------

    async def _finish_response(self, spoken: list[str]) -> None:
        assistant_text = "".join(spoken).strip()
        # A wrap-up turn is one that started with no question left to ask.
        was_wrapup = (
            self.state.current_question() is None and self.state.last_asked_index is not None
        )
        apply_turn_bookkeeping(self.state, self._last_user_text, assistant_text)
        self._last_user_text = ""

        await self._emit(PipelineEvent(PROGRESS, "", data=self.state.progress()))

        # End once the candidate has answered the final question (or the model
        # already requested end via the <<END_CALL>> sentinel).
        if was_wrapup and not self._call_ended:
            self._call_ended = True
        if self._call_ended:
            self.state.end()
            self._ensure_grading()

        await super()._finish_response(spoken)

    def end_call(self) -> None:
        """User-initiated hang-up: end the interview and grade immediately.

        Unlike the model-driven path (handled in ``_finish_response``), a user
        ``end_call`` can arrive between turns, so we finalize + start grading here
        rather than waiting for a turn to complete.
        """
        super().end_call()
        self.state.end()
        self._ensure_grading()

    # --- asynchronous grading -------------------------------------------------

    def _ensure_grading(self) -> None:
        """Kick off grading once, off the voice path."""
        if self._grading_started:
            return
        self._grading_started = True
        self._session.grading = True
        task = asyncio.create_task(self._run_grading(), name=f"osint-grade-{self._session.id}")
        _GRADING_TASKS.add(task)
        task.add_done_callback(_GRADING_TASKS.discard)

    async def _run_grading(self) -> None:
        try:
            self._session.grade = await grade_interview(self._heavy, self.state)
        except Exception:  # noqa: BLE001 - grading must never crash teardown
            logger.exception("grading task failed")
        finally:
            self._session.grading = False
        try:
            await self._emit(PipelineEvent(RESULT, "", data=self._session.grade))
        except Exception:  # noqa: BLE001 - client may already be gone; result is also on the session
            logger.debug("could not emit result event (client likely disconnected)")
