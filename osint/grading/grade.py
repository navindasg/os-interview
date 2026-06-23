"""Grade a completed interview with the heavy model (+ a neutral fallback)."""
from __future__ import annotations

import logging

from osint.grading.prompt import build_grading_prompt
from osint.grading.schema import GRADE_SCHEMA, normalize_grade
from osint.llm.heavy import HeavyModel
from osint.session.state import InterviewState

logger = logging.getLogger("osint.grading.grade")


async def grade_interview(heavy: HeavyModel, state: InterviewState) -> dict:
    """Produce a normalised grade dict; never raises."""
    system, user = build_grading_prompt(state)
    try:
        raw = await heavy.chat_json(system, user, GRADE_SCHEMA, options={"temperature": 0.2})
    except Exception:  # noqa: BLE001 - grading must not crash the session teardown
        logger.exception("grading failed; returning neutral grade")
        raw = {
            "summary": "Grading could not be completed automatically. Please review "
            "the transcript manually.",
        }
    return normalize_grade(raw)
