"""Generate the interview question set with the heavy model (+ a safe fallback).

Runs once in ``POST /start`` before the WebSocket connects, so the heavy model
never touches the latency-sensitive voice path. If generation fails or returns
nothing usable, a small template set keeps the interview functional.
"""
from __future__ import annotations

import logging

from osint import config
from osint.llm.heavy import HeavyModel
from osint.questions.prompt import build_question_prompt
from osint.questions.schema import QUESTION_SET_SCHEMA, Question, build_question_set

logger = logging.getLogger("osint.questions.generate")

_FALLBACK: tuple[Question, ...] = (
    Question("q1", "Walk me through a project on your resume you're most proud of, and your specific role in it.",
             "resume_deep_dive", "easy", expected_signals=("ownership", "concrete impact", "trade-offs")),
    Question("q2", "Describe the most technically challenging problem you've solved and how you approached it.",
             "domain_knowledge", "medium",
             expected_signals=("clear problem framing", "alternatives considered", "outcome")),
    Question("q3", "How would you design a system to handle a sudden 10x increase in traffic?",
             "system_design", "hard", expected_signals=("scaling strategy", "bottlenecks", "caching", "trade-offs")),
    Question("q4", "Tell me about a time you disagreed with a teammate on a technical decision.",
             "behavioral", "medium", expected_signals=("specific example", "communication", "resolution")),
    Question("q5", "Given an array of numbers, how would you find the two that sum to a target? Then optimize it.",
             "coding", "easy", expected_signals=("brute force first", "hash-map optimization", "complexity")),
    Question("q6", "Why are you interested in this role, and where do you see the biggest learning curve for you?",
             "role_fit", "easy", expected_signals=("genuine motivation", "self-awareness", "alignment")),
)


async def generate_questions(
    heavy: HeavyModel, resume: str, job_description: str, notes: str,
    count: int = config.QUESTION_COUNT,
) -> tuple[Question, ...]:
    """Produce a validated question set; never returns empty."""
    system, user = build_question_prompt(resume, job_description, notes, count)
    try:
        raw = await heavy.chat_json(system, user, QUESTION_SET_SCHEMA, options={"temperature": 0.5})
        questions = build_question_set(raw, max_count=config.QUESTION_COUNT_MAX)
    except Exception:  # noqa: BLE001 - any heavy-model failure must not break /start
        logger.exception("question generation failed; using fallback set")
        questions = ()
    if not questions:
        logger.warning("no usable questions generated; using template fallback")
        return _FALLBACK
    return questions
