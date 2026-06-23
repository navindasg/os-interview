"""Grade data model + the JSON Schema the heavy grader must satisfy.

Pure data + normalisation. The grader (gemma4:26b-mlx) returns JSON constrained
by :data:`GRADE_SCHEMA`; :func:`normalize_grade` clamps scores and fills missing
fields so the client always receives a well-formed grade, even on model drift.
"""
from __future__ import annotations

from typing import Final

DIMENSIONS: Final = (
    "technical_depth",
    "communication",
    "problem_solving",
    "role_fit",
    "domain_knowledge",
)

GRADE_SCHEMA: Final[dict] = {
    "type": "object",
    "required": ["overall_score", "summary", "dimensions", "strengths", "weaknesses"],
    "properties": {
        "overall_score": {"type": "integer", "minimum": 1, "maximum": 10},
        "summary": {"type": "string"},
        "dimensions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "score", "note"],
                "properties": {
                    "name": {"type": "string", "enum": list(DIMENSIONS)},
                    "score": {"type": "integer", "minimum": 1, "maximum": 10},
                    "note": {"type": "string"},
                },
            },
        },
        "per_question": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["question_id", "score", "note"],
                "properties": {
                    "question_id": {"type": "string"},
                    "score": {"type": "integer", "minimum": 1, "maximum": 10},
                    "note": {"type": "string"},
                },
            },
        },
        "strengths": {"type": "array", "items": {"type": "string"}},
        "weaknesses": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
    },
}


def _clamp_score(value: object, default: int = 5) -> int:
    """Coerce a score into the 1..10 integer range."""
    try:
        score = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return max(1, min(10, score))


def normalize_grade(raw: dict) -> dict:
    """Return a clean grade dict with clamped scores and defaulted fields."""
    if not isinstance(raw, dict):
        raw = {}
    dimensions = []
    for item in raw.get("dimensions") or []:
        if isinstance(item, dict) and item.get("name") in DIMENSIONS:
            dimensions.append(
                {
                    "name": item["name"],
                    "score": _clamp_score(item.get("score")),
                    "note": str(item.get("note", "")).strip(),
                }
            )
    per_question = []
    for item in raw.get("per_question") or []:
        if isinstance(item, dict) and item.get("question_id"):
            per_question.append(
                {
                    "question_id": str(item["question_id"]),
                    "score": _clamp_score(item.get("score")),
                    "note": str(item.get("note", "")).strip(),
                }
            )
    return {
        "overall_score": _clamp_score(raw.get("overall_score")),
        "summary": str(raw.get("summary", "")).strip(),
        "dimensions": dimensions,
        "per_question": per_question,
        "strengths": [str(s).strip() for s in (raw.get("strengths") or []) if str(s).strip()],
        "weaknesses": [str(s).strip() for s in (raw.get("weaknesses") or []) if str(s).strip()],
        "notes": str(raw.get("notes", "")).strip(),
    }
