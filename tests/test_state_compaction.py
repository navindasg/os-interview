"""Tests for the deterministic interview bookkeeping + state attribution.

These are the highest-value tests: they pin the answer-to-question attribution,
the asked/answered/advance rules, and the model-free summaries — all pure logic.
"""
from __future__ import annotations

from osint.interview.compaction import (
    apply_turn_bookkeeping,
    deterministic_answer_summary,
    is_substantive_answer,
    render_running_summary,
)
from osint.questions.schema import Question
from osint.session.state import InterviewState


def _questions(n: int = 3) -> tuple[Question, ...]:
    return tuple(
        Question(
            id=f"q{i + 1}",
            text=f"Question {i + 1}?",
            focus_area="coding" if i % 2 else "system_design",
            difficulty="medium",
            expected_signals=("signal-a", "signal-b"),
        )
        for i in range(n)
    )


def test_is_substantive_answer_threshold() -> None:
    assert not is_substantive_answer("yes")
    assert not is_substantive_answer("   ")
    assert is_substantive_answer("I built a sharded ingestion pipeline at scale.")


def test_deterministic_summary_collapses_and_clamps() -> None:
    text = "  I  did\n\n a   lot   of things " + "x" * 500
    summary = deterministic_answer_summary(text, limit=40)
    assert "\n" not in summary
    assert "  " not in summary
    assert len(summary) <= 41  # 40 + ellipsis
    assert summary.endswith("…")


def test_first_turn_asks_q1_without_attributing_an_answer() -> None:
    state = InterviewState.new(_questions())
    changed = apply_turn_bookkeeping(state, "I'm ready", "Welcome! First question…")

    assert changed["asked_id"] == "q1"
    assert changed["answered_id"] is None        # no prior question to answer
    assert state.current_index == 1
    assert state.last_asked_index == 0
    assert "q1" in state.asked
    assert not state.answered


def test_answer_is_attributed_to_previously_asked_question() -> None:
    state = InterviewState.new(_questions())
    # Turn 1: interviewer asks q1.
    apply_turn_bookkeeping(state, "ready", "Tell me about sharding.")
    # Turn 2: candidate answers q1; interviewer asks q2.
    changed = apply_turn_bookkeeping(
        state,
        "I sharded the write path by tenant id and handled rebalancing with consistent hashing.",
        "Great. Now, how would you design a rate limiter?",
    )

    assert changed["answered_id"] == "q1"   # attributed to the previously-asked q
    assert changed["asked_id"] == "q2"
    assert "q1" in state.answered
    assert "q1" in state.notes and state.notes["q1"]
    assert state.current_index == 2
    assert state.last_asked_index == 1


def test_short_answer_is_not_marked_answered() -> None:
    state = InterviewState.new(_questions())
    apply_turn_bookkeeping(state, "ready", "Q1?")
    apply_turn_bookkeeping(state, "idk", "Q2?")  # too short -> not answered
    assert "q1" not in state.answered


def test_runs_to_completion_and_flags_all_asked() -> None:
    state = InterviewState.new(_questions(2))
    c1 = apply_turn_bookkeeping(state, "ready", "Q1?")             # asks q1
    c2 = apply_turn_bookkeeping(state, "a thorough answer here", "Q2?")  # answers q1, asks q2
    c3 = apply_turn_bookkeeping(state, "another thorough answer", "thanks, that's all")  # answers q2

    assert c1["all_asked"] is False
    assert c2["all_asked"] is True               # both questions have now been asked
    assert c3["answered_id"] == "q2"             # final answer attributed to q2
    assert c3["asked_id"] is None                # nothing left to ask
    assert state.current_question() is None      # past the end
    assert state.current_index >= state.total


def test_running_summary_reflects_counts() -> None:
    state = InterviewState.new(_questions(3))
    apply_turn_bookkeeping(state, "ready", "Q1?")
    apply_turn_bookkeeping(state, "a real and detailed answer", "Q2?")
    summary = render_running_summary(state)
    assert "Asked 2 of 3" in summary
    assert "Answered" in summary
