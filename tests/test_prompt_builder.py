"""Tests for the per-turn system prompt projection."""
from __future__ import annotations

from osint.interview.compaction import apply_turn_bookkeeping
from osint.interview.prompt_builder import build_system_prompt
from osint.questions.schema import Question
from osint.session.state import InterviewState


def _state() -> InterviewState:
    questions = (
        Question("q1", "Tell me about sharding.", "system_design", "medium",
                 expected_signals=("partitioning", "rebalancing")),
        Question("q2", "Design a rate limiter.", "system_design", "hard",
                 expected_signals=("token bucket",)),
        Question("q3", "Walk me through a hard bug.", "behavioral", "easy"),
    )
    return InterviewState.new(questions)


def test_prompt_includes_protocol_and_next_question() -> None:
    state = _state()
    prompt = build_system_prompt(state, role_summary="Senior backend role.")
    assert "<<END_CALL>>" in prompt
    assert "fetch_coding_problem" in prompt
    assert "ASK NEXT" in prompt
    assert "Tell me about sharding." in prompt
    assert "partitioning" in prompt          # expected signals surfaced to the model
    assert "Senior backend role." in prompt
    assert "q2 (system_design)" in prompt     # remaining listed


def test_prompt_carries_asked_notes_after_a_turn() -> None:
    state = _state()
    apply_turn_bookkeeping(state, "ready", "Tell me about sharding.")  # asks q1
    apply_turn_bookkeeping(
        state, "I partitioned by tenant and rebalanced with consistent hashing.", "Now design a rate limiter."
    )  # answers q1, asks q2 -> pointer advances to q3
    prompt = build_system_prompt(state)

    assert "ALREADY ASKED" in prompt
    assert "q1" in prompt
    assert "consistent hashing" in prompt     # the answer note is embedded
    assert "Walk me through a hard bug." in prompt  # q3 is now "ask next"


def test_prompt_wraps_up_when_no_questions_remain() -> None:
    state = _state()
    # Exhaust all questions.
    apply_turn_bookkeeping(state, "ready", "q1?")
    apply_turn_bookkeeping(state, "a thorough answer about partitioning", "q2?")
    apply_turn_bookkeeping(state, "a thorough answer about token buckets", "q3?")
    apply_turn_bookkeeping(state, "a thorough answer about a nasty race", "thanks")
    prompt = build_system_prompt(state)
    assert "<<END_CALL>>" in prompt
    assert "All prepared questions" in prompt
