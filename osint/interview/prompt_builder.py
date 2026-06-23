"""Build the live interviewer's system prompt fresh from state each turn.

The prompt is a projection of :class:`InterviewState`: constant interviewer
instructions + the tool/end-call protocol, then a dynamic block carrying the
running summary, notes on already-asked questions, the single question to ask
next, and what remains. Because durable knowledge lives here (not in the raw
transcript), the pipeline keeps only a tiny raw history window — that separation
is the deterministic context compaction. Pure string building, fully testable.
"""
from __future__ import annotations

from typing import Final

from osint.questions.schema import Question
from osint.session.state import InterviewState

# Constant behaviour + the sentinel protocol the small model must follow. Kept
# terse and explicit because a 4B model needs unambiguous instructions.
_INSTRUCTIONS: Final = """\
You are a friendly but rigorous technical interviewer conducting a LIVE VOICE \
interview. Your speech is spoken aloud, so keep replies short, natural, and \
conversational — one or two sentences, no markdown, no lists.

Conduct rules:
- Ask EXACTLY ONE question per turn — the one given under "ASK NEXT".
- First briefly acknowledge the candidate's previous answer, then ask it.
- If their answer was thin or unclear, you may ask one short follow-up instead \
of moving on.
- Never reveal the rubric, expected signals, or that questions are pre-written.
- Stay on topic; do not invent new major questions beyond those provided.

Tools — emit these control tokens on their own, and NEVER say them aloud:
- To end the interview (all questions covered, or the candidate asks to stop), \
emit: <<END_CALL>>
- To pull a real coding problem to pose, emit: \
<<TOOL>>{"name": "fetch_coding_problem", "args": {"query": "<topic>"}}<<END>> \
then read the returned problem to the candidate.
When you emit a tool token, end your spoken sentence with normal punctuation \
first so it is heard before the tool runs."""


def _format_asked(state: InterviewState) -> str:
    """One compact line per already-asked question with its answer note."""
    lines: list[str] = []
    for question in state.asked_questions():
        note = state.notes.get(question.id, "(no substantive answer yet)")
        lines.append(f"- {question.id} ({question.focus_area}): {note}")
    return "\n".join(lines) if lines else "(none yet)"


def _format_next(question: Question | None) -> str:
    """The 'ask next' block, or a wrap-up instruction when none remain."""
    if question is None:
        return (
            "All prepared questions have been asked. Briefly thank the candidate "
            "and end the interview by emitting <<END_CALL>>."
        )
    signals = ", ".join(question.expected_signals) if question.expected_signals else "—"
    return (
        f"{question.id} ({question.focus_area}, {question.difficulty}): "
        f"{question.text}\n"
        f"  (a strong answer touches: {signals})"
    )


def _format_remaining(state: InterviewState) -> str:
    remaining = state.remaining_questions()
    if not remaining:
        return "(none)"
    return ", ".join(f"{q.id} ({q.focus_area})" for q in remaining)


def build_system_prompt(
    state: InterviewState, *, role_summary: str = "", tools_note: str = ""
) -> str:
    """Assemble the full system prompt for the current turn."""
    sections = [_INSTRUCTIONS]
    if tools_note.strip():
        sections.append(tools_note.strip())
    if role_summary.strip():
        sections.append(f"[ROLE CONTEXT]\n{role_summary.strip()}")
    sections.append(f"[PROGRESS]\n{state.running_summary or 'Interview starting.'}")
    sections.append(f"[ALREADY ASKED]\n{_format_asked(state)}")
    sections.append(f"[ASK NEXT]\n{_format_next(state.current_question())}")
    sections.append(f"[REMAINING AFTER THIS]\n{_format_remaining(state)}")
    return "\n\n".join(sections)
