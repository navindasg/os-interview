"""Interview question data model + the JSON Schema the heavy model must satisfy.

Pure data + validation, no model calls — so it is fully unit-testable. The
heavy model returns JSON constrained by :data:`QUESTION_SET_SCHEMA`; we then
normalise it into immutable :class:`Question` values (stable ids, clamped count)
so the rest of the app never sees a malformed or oversized question set.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from osint import config

FOCUS_AREAS: Final = (
    "resume_deep_dive",
    "system_design",
    "coding",
    "behavioral",
    "domain_knowledge",
    "role_fit",
)
DIFFICULTIES: Final = ("easy", "medium", "hard")


@dataclass(frozen=True)
class Question:
    """One interview question with grading hints. Immutable once generated."""

    id: str
    text: str
    focus_area: str
    difficulty: str
    rubric: str = ""
    expected_signals: tuple[str, ...] = field(default_factory=tuple)


# JSON Schema passed to Ollama's ``format=`` for constrained decoding.
QUESTION_SET_SCHEMA: Final[dict] = {
    "type": "object",
    "required": ["questions"],
    "properties": {
        "questions": {
            "type": "array",
            "minItems": config.QUESTION_COUNT_MIN,
            "maxItems": config.QUESTION_COUNT_MAX,
            "items": {
                "type": "object",
                "required": ["text", "focus_area", "difficulty", "expected_signals"],
                "properties": {
                    "text": {"type": "string"},
                    "focus_area": {"type": "string", "enum": list(FOCUS_AREAS)},
                    "difficulty": {"type": "string", "enum": list(DIFFICULTIES)},
                    "rubric": {"type": "string"},
                    "expected_signals": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 6,
                    },
                },
            },
        }
    },
}


def _coerce_question(raw: dict, index: int) -> Question:
    """Normalise one raw item into a Question, assigning a stable id."""
    focus = str(raw.get("focus_area", "")).strip()
    difficulty = str(raw.get("difficulty", "")).strip()
    signals = raw.get("expected_signals") or []
    return Question(
        id=f"q{index + 1}",
        text=str(raw.get("text", "")).strip(),
        focus_area=focus if focus in FOCUS_AREAS else "role_fit",
        difficulty=difficulty if difficulty in DIFFICULTIES else "medium",
        rubric=str(raw.get("rubric", "")).strip(),
        expected_signals=tuple(str(s).strip() for s in signals if str(s).strip()),
    )


def build_question_set(raw: dict, *, max_count: int = config.QUESTION_COUNT_MAX) -> tuple[Question, ...]:
    """Validate + normalise the heavy model's output into Question values.

    Drops empty-text items, assigns sequential ids (``q1..qN``), and clamps to
    ``max_count``. Returns an empty tuple if nothing usable was produced (the
    caller then falls back to a template set).
    """
    items = raw.get("questions") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return ()
    questions: list[Question] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        question = _coerce_question(item, len(questions))
        if question.text:
            questions.append(question)
        if len(questions) >= max_count:
            break
    return tuple(questions)
