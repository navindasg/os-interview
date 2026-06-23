"""Prompt builder for heavy-model grading (pure string assembly)."""
from __future__ import annotations

from typing import Final

from osint.session.state import InterviewState

_SYSTEM: Final = """\
You are a rigorous, fair interview grader. Score the candidate from the \
transcript against each question's rubric and expected signals. Cite specific \
evidence from the transcript; do not reward fluency without substance. Be \
constructive in the notes.

Return ONLY a JSON object of EXACTLY this shape (no markdown, no commentary). \
All scores are integers from 1 to 10:
{
  "overall_score": 7,
  "summary": "one-paragraph overall assessment",
  "dimensions": [
    {"name": "<one of: technical_depth, communication, problem_solving, role_fit, domain_knowledge>",
     "score": 7, "note": "evidence-based note"}
  ],
  "per_question": [
    {"question_id": "q1", "score": 7, "note": "how they did on this question"}
  ],
  "strengths": ["..."],
  "weaknesses": ["..."],
  "notes": "actionable advice for the candidate"
}"""


def _render_questions(state: InterviewState) -> str:
    lines: list[str] = []
    for question in state.questions:
        signals = ", ".join(question.expected_signals) if question.expected_signals else "—"
        rubric = question.rubric or "—"
        lines.append(
            f"- {question.id} [{question.focus_area}/{question.difficulty}] "
            f"{question.text}\n    rubric: {rubric}\n    signals: {signals}"
        )
    return "\n".join(lines) if lines else "(no questions)"


def _render_transcript(state: InterviewState) -> str:
    if not state.transcript:
        return "(no exchange recorded)"
    role_label = {"user": "Candidate", "assistant": "Interviewer"}
    return "\n".join(f"{role_label.get(role, role)}: {text}" for role, text in state.transcript)


def build_grading_prompt(state: InterviewState) -> tuple[str, str]:
    """Return (system, user) prompts for grading the completed interview."""
    user = (
        "QUESTIONS, RUBRICS AND EXPECTED SIGNALS:\n"
        f"{_render_questions(state)}\n\n"
        "FULL TRANSCRIPT:\n"
        f"{_render_transcript(state)}\n\n"
        "Grade the candidate as JSON."
    )
    return _SYSTEM, user
