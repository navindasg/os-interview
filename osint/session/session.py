"""The Session: per-interview bundle of state, role context, and the grade slot."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from osint.questions.schema import Question
from osint.session.state import InterviewState


@dataclass
class Session:
    """Everything one interview connection needs, keyed by ``id`` in the store."""

    id: str
    state: InterviewState
    role_summary: str = ""
    created_at: float = field(default_factory=time.time)
    grade: dict | None = None
    grading: bool = False
    active_problem: str = ""  # last coding problem fetched by a tool

    @property
    def ended(self) -> bool:
        return self.state.ended


def new_session(questions: tuple[Question, ...], role_summary: str = "") -> Session:
    """Create a fresh session over ``questions`` with a unique id."""
    return Session(
        id=uuid.uuid4().hex,
        state=InterviewState.new(questions),
        role_summary=role_summary,
    )
