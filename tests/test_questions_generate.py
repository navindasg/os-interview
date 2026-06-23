"""Tests for question generation (model success + fallback) and the prompt."""
from __future__ import annotations

from typing import Any

from osint.questions.generate import _FALLBACK, generate_questions
from osint.questions.prompt import build_question_prompt


class FakeHeavy:
    def __init__(self, payload: dict | None = None, fail: bool = False) -> None:
        self._payload = payload
        self._fail = fail

    async def chat_json(self, system: str, user: str, schema: dict, *, options: Any = None) -> dict:
        if self._fail:
            raise RuntimeError("model unavailable")
        return self._payload or {}


async def test_generate_uses_model_output() -> None:
    heavy = FakeHeavy(payload={
        "questions": [
            {"text": "Describe your hardest bug.", "focus_area": "behavioral",
             "difficulty": "medium", "expected_signals": ["specifics", "impact"]},
        ]
    })
    questions = await generate_questions(heavy, "resume", "jd", "notes", count=6)
    assert questions[0].text == "Describe your hardest bug."
    assert questions[0].id == "q1"


async def test_generate_falls_back_when_model_fails() -> None:
    questions = await generate_questions(FakeHeavy(fail=True), "r", "j", "n")
    assert questions == _FALLBACK
    assert len(questions) >= 6


async def test_generate_falls_back_on_empty_output() -> None:
    questions = await generate_questions(FakeHeavy(payload={"questions": []}), "r", "j", "n")
    assert questions == _FALLBACK


def test_build_question_prompt_embeds_inputs() -> None:
    system, user = build_question_prompt("RESUME_BODY", "JD_BODY", "NOTE_BODY", 7)
    assert "RESUME_BODY" in user and "JD_BODY" in user and "NOTE_BODY" in user
    assert "7" in user
    assert "interviewer" in system.lower()


def test_build_question_prompt_handles_empty_notes() -> None:
    _, user = build_question_prompt("r", "j", "", 6)
    assert "(none)" in user
