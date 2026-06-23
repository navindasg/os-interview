"""Tests for question-set + grade normalization (model-output hardening)."""
from __future__ import annotations

from osint.grading.schema import normalize_grade
from osint.llm.structured import _extract_json
from osint.questions.schema import build_question_set


def test_extract_json_strips_fences_and_prose() -> None:
    assert _extract_json('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert _extract_json('{"a": 1}') == '{"a": 1}'
    assert _extract_json('Sure! Here it is:\n{"a": 1}\nHope that helps.') == '{"a": 1}'
    assert _extract_json('```\n{"a": 1}\n```') == '{"a": 1}'


def test_build_question_set_assigns_ids_and_coerces_enums() -> None:
    raw = {
        "questions": [
            {"text": "Tell me about X", "focus_area": "coding", "difficulty": "hard",
             "expected_signals": ["a", "b"]},
            {"text": "", "focus_area": "coding", "difficulty": "easy", "expected_signals": ["x"]},  # dropped
            {"text": "Bad enums", "focus_area": "nonsense", "difficulty": "huge",
             "expected_signals": ["s"]},
        ]
    }
    questions = build_question_set(raw)
    assert [q.id for q in questions] == ["q1", "q2"]      # empty one dropped, ids re-sequenced
    assert questions[0].focus_area == "coding"
    assert questions[1].focus_area == "role_fit"          # invalid -> default
    assert questions[1].difficulty == "medium"            # invalid -> default


def test_build_question_set_clamps_count() -> None:
    raw = {"questions": [
        {"text": f"Q{i}", "focus_area": "coding", "difficulty": "easy", "expected_signals": ["x"]}
        for i in range(50)
    ]}
    questions = build_question_set(raw, max_count=8)
    assert len(questions) == 8


def test_build_question_set_handles_garbage() -> None:
    assert build_question_set({}) == ()
    assert build_question_set({"questions": "nope"}) == ()


def test_normalize_grade_clamps_and_defaults() -> None:
    grade = normalize_grade({
        "overall_score": 42,                # clamped to 10
        "summary": "  solid  ",
        "dimensions": [
            {"name": "technical_depth", "score": -3, "note": "weak"},  # clamped to 1
            {"name": "not_a_dimension", "score": 5, "note": "x"},      # dropped
        ],
        "strengths": ["clear", "  "],
        "weaknesses": [],
    })
    assert grade["overall_score"] == 10
    assert grade["summary"] == "solid"
    assert len(grade["dimensions"]) == 1
    assert grade["dimensions"][0]["score"] == 1
    assert grade["strengths"] == ["clear"]


def test_normalize_grade_handles_empty() -> None:
    grade = normalize_grade({})
    assert 1 <= grade["overall_score"] <= 10
    assert grade["dimensions"] == []
    assert grade["strengths"] == []
