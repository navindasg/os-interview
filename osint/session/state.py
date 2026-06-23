"""InterviewState: the durable, per-session source of truth.

This is the one deliberately-stateful aggregate in the app: the interview
pipeline mutates it through the methods below at the end of every turn (mirroring
how osvoice's Pipeline owns its mutable history). Two context surfaces live here
and are kept strictly separate:

* ``transcript`` — the complete, append-only record, used ONLY for grading and
  never sent to the live model.
* the structured progress (``asked``/``answered``/``notes``/``current_index``) —
  a compact projection the per-turn system prompt is rebuilt from, so the live
  model always knows what was asked and what's next without re-reading history.

Conversation ordering: the interviewer asks ``questions[current_index]`` in its
reply, then the candidate answers it in the FOLLOWING turn. So an answer is
attributed to ``last_asked_index`` (the question posed in the previous reply),
while ``current_index`` always points at the question to ask next. All reads are
pure; all writes go through the small methods here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from osint.questions.schema import Question


@dataclass
class InterviewState:
    """Tracks interview progress + the full transcript for one session."""

    questions: tuple[Question, ...]
    current_index: int = 0           # question to ASK next
    last_asked_index: int | None = None  # question posed in the previous reply
    asked: set[str] = field(default_factory=set)
    answered: set[str] = field(default_factory=set)
    notes: dict[str, str] = field(default_factory=dict)  # question_id -> answer summary
    transcript: list[tuple[str, str]] = field(default_factory=list)  # (role, text)
    running_summary: str = ""
    ended: bool = False

    @classmethod
    def new(cls, questions: tuple[Question, ...]) -> "InterviewState":
        """Start a fresh interview over ``questions``."""
        return cls(questions=tuple(questions))

    # --- reads (pure) ---------------------------------------------------------

    @property
    def total(self) -> int:
        return len(self.questions)

    def question_at(self, index: int | None) -> Question | None:
        if index is None or not (0 <= index < len(self.questions)):
            return None
        return self.questions[index]

    def current_question(self) -> Question | None:
        """The question to ask next, or None once every question is asked."""
        return self.question_at(self.current_index)

    def last_asked_question(self) -> Question | None:
        """The question posed in the previous reply (the one being answered now)."""
        return self.question_at(self.last_asked_index)

    def remaining_questions(self) -> tuple[Question, ...]:
        """Questions strictly after the one to ask next."""
        return self.questions[self.current_index + 1:]

    def asked_questions(self) -> list[Question]:
        return [q for q in self.questions if q.id in self.asked]

    def all_asked(self) -> bool:
        return self.total > 0 and all(q.id in self.asked for q in self.questions)

    def progress(self) -> dict:
        """Compact progress snapshot for the client's question tracker."""
        current = self.current_question()
        return {
            "current_index": self.current_index,
            "asked": len(self.asked),
            "answered": len(self.answered),
            "total": self.total,
            "current_id": current.id if current else None,
            "ended": self.ended,
        }

    # --- writes (the only mutation points) ------------------------------------

    def mark_asked(self, question_id: str) -> None:
        self.asked.add(question_id)

    def mark_answered(self, question_id: str) -> None:
        self.answered.add(question_id)

    def set_note(self, question_id: str, summary: str) -> None:
        if summary.strip():
            self.notes[question_id] = summary.strip()

    def advance_after_asking(self) -> None:
        """Record that the current question was just asked, then point at the next."""
        if 0 <= self.current_index < self.total:
            self.last_asked_index = self.current_index
            self.current_index += 1

    def record_turn(self, user_text: str, assistant_text: str) -> None:
        """Append the just-finished exchange to the full grading transcript."""
        if user_text.strip():
            self.transcript.append(("user", user_text.strip()))
        if assistant_text.strip():
            self.transcript.append(("assistant", assistant_text.strip()))

    def set_running_summary(self, summary: str) -> None:
        self.running_summary = summary

    def end(self) -> None:
        self.ended = True
