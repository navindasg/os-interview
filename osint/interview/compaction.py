"""Deterministic end-of-turn bookkeeping + context compaction.

The interview's context is a *projection of structured state*, recomputed every
turn, not an ever-growing log. At the end of each turn this module:

1. appends the exchange to the full transcript (grading only);
2. attributes the candidate's answer to the previously-asked question and, if it
   was substantive, marks it answered + records a one-line summary;
3. marks the just-asked question and advances the pointer;
4. re-renders the running summary from counters + notes.

Every step is a pure function or a single state mutation — no model call — so
perceived latency is zero and the behaviour is fully unit-testable. The optional
prose answer summary (a model call) is layered on separately by the bookkeeper
and is never on this critical path; here we use a deterministic truncation.
"""
from __future__ import annotations

import re
from typing import Final

from osint import config
from osint.session.state import InterviewState

_WS_RE: Final = re.compile(r"\s+")


def is_substantive_answer(text: str) -> bool:
    """True when a candidate reply is long enough to count as a real answer."""
    return len(text.strip()) >= config.MIN_ANSWER_CHARS


def deterministic_answer_summary(text: str, limit: int = config.ANSWER_SUMMARY_CHARS) -> str:
    """A model-free one-line summary: collapse whitespace and clamp length."""
    collapsed = _WS_RE.sub(" ", text).strip()
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[:limit].rstrip() + "…"


def render_running_summary(state: InterviewState) -> str:
    """Template a progress summary from structured counters (no model call)."""
    if state.total == 0:
        return "No questions prepared."
    parts = [f"Asked {len(state.asked)} of {state.total} questions."]
    if state.answered:
        covered = ", ".join(
            f"{q.focus_area} ({q.id})" for q in state.questions if q.id in state.answered
        )
        parts.append(f"Answered: {covered}.")
    current = state.current_question()
    if current is not None:
        parts.append(f"Up next: {current.focus_area} ({current.id}).")
    else:
        parts.append("All questions covered.")
    return " ".join(parts)


def apply_turn_bookkeeping(
    state: InterviewState, user_text: str, assistant_text: str
) -> dict:
    """Deterministically update ``state`` at the end of a turn; return what changed.

    Ordering matters: the candidate's reply this turn answers the question posed
    in the PREVIOUS reply (``last_asked_index``), while the assistant's reply this
    turn poses ``current_index``.
    """
    state.record_turn(user_text, assistant_text)

    answered_id: str | None = None
    previous = state.last_asked_question()
    if previous is not None and is_substantive_answer(user_text):
        state.mark_answered(previous.id)
        state.set_note(previous.id, deterministic_answer_summary(user_text))
        answered_id = previous.id

    asked_id: str | None = None
    current = state.current_question()
    if current is not None:
        state.mark_asked(current.id)
        asked_id = current.id
        state.advance_after_asking()

    state.set_running_summary(render_running_summary(state))
    return {
        "asked_id": asked_id,
        "answered_id": answered_id,
        "all_asked": state.all_asked(),
    }
