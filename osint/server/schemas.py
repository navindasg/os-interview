"""Small response shaping helpers for the REST API."""
from __future__ import annotations

from osint.questions.schema import Question

# How much of the JD to carry into the live interviewer's system prompt.
_ROLE_SUMMARY_CHARS = 800


def public_question(question: Question) -> dict:
    """Client-safe view of a question (rubric + expected signals withheld)."""
    return {
        "id": question.id,
        "text": question.text,
        "focus_area": question.focus_area,
        "difficulty": question.difficulty,
    }


def role_summary(job_description: str) -> str:
    """A short JD-derived context string for the interviewer prompt."""
    jd = job_description.strip()
    return jd if len(jd) <= _ROLE_SUMMARY_CHARS else jd[:_ROLE_SUMMARY_CHARS].rstrip() + "…"
